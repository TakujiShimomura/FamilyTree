import csv
import json
import tkinter as tk
import uuid
from dataclasses import asdict, dataclass
from datetime import date
from io import StringIO
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Sequence


CSV_COLUMNS = ("id", "name", "parent1_id", "parent2_id", "birth_date", "death_date")


@dataclass
class Person:
    id: str
    name: str
    parent1_id: str = ""
    parent2_id: str = ""
    birth_date: str = ""
    death_date: str = ""


def validate_people(people: Sequence[Person]) -> None:
    people_by_id: Dict[str, Person] = {}
    for person in people:
        if not isinstance(person.id, str) or not person.id or person.id in people_by_id:
            raise ValueError("人物IDが空、または重複しています。")
        if not isinstance(person.name, str):
            raise ValueError("人物名は文字列で指定してください。")
        if not person.name.strip():
            raise ValueError("名前が空の人物がいます。")
        for field_name in ("parent1_id", "parent2_id", "birth_date", "death_date"):
            if not isinstance(getattr(person, field_name), str):
                raise ValueError("人物データの{}は文字列で指定してください。".format(field_name))
        for label, value in (("生年月日", person.birth_date), ("死亡日", person.death_date)):
            if value:
                try:
                    date.fromisoformat(value)
                except ValueError:
                    raise ValueError("{}はYYYY-MM-DD形式で入力してください。".format(label))
        if person.parent1_id and person.parent1_id == person.parent2_id:
            raise ValueError("親1と親2に同じ人物は指定できません。")
        people_by_id[person.id] = person

    for person in people:
        for parent_id in (person.parent1_id, person.parent2_id):
            if parent_id and parent_id not in people_by_id:
                raise ValueError("{}の親がデータに存在しません。".format(person.name))
            if parent_id == person.id:
                raise ValueError("{}自身を親には指定できません。".format(person.name))

    visited = set()
    visiting = set()

    def visit(person_id: str) -> None:
        if person_id in visiting:
            raise ValueError("親子関係に循環があります。親の指定を確認してください。")
        if person_id in visited:
            return
        visiting.add(person_id)
        person = people_by_id[person_id]
        for parent_id in (person.parent1_id, person.parent2_id):
            if parent_id:
                visit(parent_id)
        visiting.remove(person_id)
        visited.add(person_id)

    for person_id in people_by_id:
        visit(person_id)


def people_to_json(people: Sequence[Person]) -> str:
    validate_people(people)
    return json.dumps(
        {"people": [asdict(person) for person in people]},
        ensure_ascii=False,
        indent=2,
    )


def people_from_json(text: str) -> List[Person]:
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("people"), list):
        raise ValueError("JSONは {\"people\": [...]} の形式にしてください。")
    people = []
    for entry in data["people"]:
        if not isinstance(entry, dict):
            raise ValueError("JSON内の人物データが正しくありません。")
        people.append(Person(**{key: entry.get(key, "") for key in CSV_COLUMNS}))
    validate_people(people)
    return people


def people_to_csv(people: Sequence[Person]) -> str:
    validate_people(people)
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(asdict(person) for person in people)
    return output.getvalue()


def people_from_csv(text: str) -> List[Person]:
    reader = csv.DictReader(StringIO(text, newline=""))
    if reader.fieldnames is None or not set(CSV_COLUMNS).issubset(reader.fieldnames):
        raise ValueError("CSVに必要な列がありません。")
    people = [
        Person(**{key: row.get(key, "") or "" for key in CSV_COLUMNS})
        for row in reader
    ]
    validate_people(people)
    return people


def plantuml_source(people: Sequence[Person]) -> str:
    validate_people(people)
    lines = ["@startuml", "hide empty members", "skinparam objectAttributeIconSize 0", ""]
    people_by_id = {person.id: person for person in people}
    aliases = {person.id: "person{}".format(index + 1) for index, person in enumerate(people)}
    for person in people:
        details = [person.name]
        if person.birth_date:
            details.append("生年月日: " + person.birth_date)
        if person.death_date:
            details.append("死亡日: " + person.death_date)
        label = "\\n".join(
            detail.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")
            for detail in details
        )
        lines.append('object "{}" as {}'.format(label, aliases[person.id]))
    for person in people:
        child_alias = aliases[person.id]
        for parent_id in (person.parent1_id, person.parent2_id):
            if parent_id:
                parent_alias = aliases[people_by_id[parent_id].id]
                lines.append("{} --> {}".format(parent_alias, child_alias))
    lines.extend(["", "@enduml", ""])
    return "\n".join(lines)


class FamilyTreeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("家系図")
        self.root.geometry("920x600")
        self.people: List[Person] = []
        self.file_path: Optional[Path] = None
        self.editing_id: Optional[str] = None
        self.parent_options: Dict[str, str] = {}

        self.name_var = tk.StringVar()
        self.parent1_var = tk.StringVar()
        self.parent2_var = tk.StringVar()
        self.birth_var = tk.StringVar()
        self.death_var = tk.StringVar()

        self._build_ui()
        self._refresh_people()

    def _build_ui(self) -> None:
        toolbar = ttk.Frame(self.root, padding=8)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="読み込み", command=self._open_file).pack(side="left", padx=3)
        ttk.Button(toolbar, text="保存", command=self._save_file).pack(side="left", padx=3)
        ttk.Button(toolbar, text="名前を付けて保存", command=self._save_as).pack(side="left", padx=3)
        ttk.Button(toolbar, text="PlantUMLを書き出し", command=self._export_plantuml).pack(
            side="left", padx=3
        )

        form = ttk.LabelFrame(self.root, text="人物の登録・編集", padding=8)
        form.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Label(form, text="名前").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        ttk.Entry(form, textvariable=self.name_var, width=24).grid(
            row=0, column=1, sticky="ew", padx=4, pady=4
        )
        ttk.Label(form, text="親1").grid(row=0, column=2, sticky="w", padx=4, pady=4)
        self.parent1_combo = ttk.Combobox(form, textvariable=self.parent1_var, state="readonly")
        self.parent1_combo.grid(row=0, column=3, sticky="ew", padx=4, pady=4)
        ttk.Label(form, text="親2").grid(row=0, column=4, sticky="w", padx=4, pady=4)
        self.parent2_combo = ttk.Combobox(form, textvariable=self.parent2_var, state="readonly")
        self.parent2_combo.grid(row=0, column=5, sticky="ew", padx=4, pady=4)
        ttk.Label(form, text="生年月日").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        ttk.Entry(form, textvariable=self.birth_var, width=24).grid(
            row=1, column=1, sticky="ew", padx=4, pady=4
        )
        ttk.Label(form, text="死亡日").grid(row=1, column=2, sticky="w", padx=4, pady=4)
        ttk.Entry(form, textvariable=self.death_var, width=24).grid(
            row=1, column=3, sticky="ew", padx=4, pady=4
        )
        ttk.Label(form, text="日付はYYYY-MM-DD形式（不明なら空欄）").grid(
            row=1, column=4, columnspan=2, sticky="w", padx=4, pady=4
        )
        for column in (1, 3, 5):
            form.columnconfigure(column, weight=1)

        actions = ttk.Frame(form)
        actions.grid(row=2, column=0, columnspan=6, sticky="w", padx=4, pady=(6, 0))
        ttk.Button(actions, text="登録・更新", command=self._submit_person).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="入力クリア", command=self._clear_form).pack(side="left", padx=6)
        ttk.Button(actions, text="選択人物を削除", command=self._delete_person).pack(side="left", padx=6)

        listing = ttk.LabelFrame(self.root, text="登録済みの人物（行を選択すると編集できます）", padding=8)
        listing.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        columns = ("name", "parent1", "parent2", "birth_date", "death_date")
        self.tree = ttk.Treeview(listing, columns=columns, show="headings", selectmode="browse")
        headings = {
            "name": "名前",
            "parent1": "親1",
            "parent2": "親2",
            "birth_date": "生年月日",
            "death_date": "死亡日",
        }
        widths = {"name": 180, "parent1": 150, "parent2": 150, "birth_date": 130, "death_date": 130}
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="w")
        scrollbar = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._select_person)

        self.status_var = tk.StringVar(value="未保存のデータ")
        ttk.Label(self.root, textvariable=self.status_var, anchor="w", padding=(10, 4)).pack(fill="x")

    def _refresh_people(self) -> None:
        people_by_id = {person.id: person for person in self.people}
        for row in self.tree.get_children():
            self.tree.delete(row)
        for person in self.people:
            parent1 = people_by_id[person.parent1_id].name if person.parent1_id else ""
            parent2 = people_by_id[person.parent2_id].name if person.parent2_id else ""
            self.tree.insert(
                "",
                "end",
                iid=person.id,
                values=(person.name, parent1, parent2, person.birth_date, person.death_date),
            )
        options = {"": ""}
        for person in self.people:
            if person.id != self.editing_id:
                label = "{} [{}]".format(person.name, person.id[:8])
                options[label] = person.id
        self.parent_options = options
        labels = list(options)
        self.parent1_combo["values"] = labels
        self.parent2_combo["values"] = labels

    def _selected_parent_id(self, value: str) -> str:
        return self.parent_options.get(value, "")

    def _parent_label(self, person_id: str) -> str:
        for label, option_id in self.parent_options.items():
            if option_id == person_id and person_id:
                return label
        return ""

    def _select_person(self, _event: tk.Event) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        person_id = selection[0]
        person = next((item for item in self.people if item.id == person_id), None)
        if person is None:
            return
        self.editing_id = person.id
        self._refresh_people()
        self.name_var.set(person.name)
        self.parent1_var.set(self._parent_label(person.parent1_id))
        self.parent2_var.set(self._parent_label(person.parent2_id))
        self.birth_var.set(person.birth_date)
        self.death_var.set(person.death_date)

    def _clear_form(self) -> None:
        self.editing_id = None
        self.name_var.set("")
        self.parent1_var.set("")
        self.parent2_var.set("")
        self.birth_var.set("")
        self.death_var.set("")
        self.tree.selection_remove(*self.tree.selection())
        self._refresh_people()

    def _submit_person(self) -> None:
        person = Person(
            id=self.editing_id or uuid.uuid4().hex,
            name=self.name_var.get().strip(),
            parent1_id=self._selected_parent_id(self.parent1_var.get()),
            parent2_id=self._selected_parent_id(self.parent2_var.get()),
            birth_date=self.birth_var.get().strip(),
            death_date=self.death_var.get().strip(),
        )
        updated = [item for item in self.people if item.id != self.editing_id]
        updated.append(person)
        try:
            validate_people(updated)
        except ValueError as error:
            messagebox.showerror("入力内容を確認してください", str(error), parent=self.root)
            return
        self.people = updated
        self._clear_form()
        self.status_var.set("未保存のデータ")

    def _delete_person(self) -> None:
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("人物の削除", "削除する人物を一覧から選択してください。", parent=self.root)
            return
        person_id = selection[0]
        person = next(item for item in self.people if item.id == person_id)
        if not messagebox.askyesno(
            "人物の削除",
            "{}を削除しますか？この人物を親に指定している関係も解除されます。".format(person.name),
            parent=self.root,
        ):
            return
        self.people = [
            Person(
                id=item.id,
                name=item.name,
                parent1_id="" if item.parent1_id == person_id else item.parent1_id,
                parent2_id="" if item.parent2_id == person_id else item.parent2_id,
                birth_date=item.birth_date,
                death_date=item.death_date,
            )
            for item in self.people
            if item.id != person_id
        ]
        self._clear_form()
        self.status_var.set("未保存のデータ")

    def _open_file(self) -> None:
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="家系データを読み込む",
            filetypes=(("JSON / CSV", "*.json *.csv"), ("JSON", "*.json"), ("CSV", "*.csv")),
        )
        if not filename:
            return
        path = Path(filename)
        try:
            text = path.read_text(encoding="utf-8-sig")
            if path.suffix.lower() == ".json":
                people = people_from_json(text)
            elif path.suffix.lower() == ".csv":
                people = people_from_csv(text)
            else:
                raise ValueError("JSONまたはCSVファイルを選択してください。")
        except (OSError, UnicodeError, json.JSONDecodeError, csv.Error, TypeError, ValueError) as error:
            messagebox.showerror("読み込みエラー", str(error), parent=self.root)
            return
        self.people = people
        self.file_path = path
        self._clear_form()
        self.status_var.set("読み込み: {}".format(path.name))

    def _save_file(self) -> None:
        if self.file_path is None:
            self._save_as()
            return
        self._write_data(self.file_path)

    def _save_as(self) -> None:
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="家系データを保存",
            defaultextension=".json",
            filetypes=(("JSON", "*.json"), ("CSV", "*.csv")),
        )
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".json")
        self._write_data(path)

    def _write_data(self, path: Path) -> None:
        try:
            if path.suffix.lower() == ".json":
                text = people_to_json(self.people)
            elif path.suffix.lower() == ".csv":
                text = people_to_csv(self.people)
            else:
                raise ValueError("保存先の拡張子は.jsonまたは.csvにしてください。")
            path.write_text(text, encoding="utf-8")
        except (OSError, UnicodeError, csv.Error, TypeError, ValueError) as error:
            messagebox.showerror("保存エラー", str(error), parent=self.root)
            return
        self.file_path = path
        self.status_var.set("保存: {}".format(path.name))

    def _export_plantuml(self) -> None:
        if not self.people:
            messagebox.showinfo("PlantUML出力", "先に人物を登録してください。", parent=self.root)
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="PlantUMLファイルを保存",
            defaultextension=".puml",
            filetypes=(("PlantUML", "*.puml"),),
        )
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".puml")
        try:
            path.write_text(plantuml_source(self.people), encoding="utf-8")
        except (OSError, UnicodeError, ValueError) as error:
            messagebox.showerror("PlantUML出力エラー", str(error), parent=self.root)
            return
        self.status_var.set("PlantUMLを書き出しました: {}".format(path.name))


def main() -> None:
    root = tk.Tk()
    FamilyTreeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
