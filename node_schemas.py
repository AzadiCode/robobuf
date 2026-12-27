"""قرارداد هر Node: ورودی، خروجی، فیلد تنظیمات و متادیتای نمایش."""
from dataclasses import dataclass, field
from typing import Any

SCHEMA_VERSION = 1


@dataclass
class FieldSpec:
    key: str
    label: str
    type: str = "text"  # text, textarea, number, boolean, select, variable, json,
    # keyvalue, conditions, buttons, options, form_fields, keyboard
    default: Any = None
    options: list | None = None  # [{value, label}]
    placeholder: str = ""
    help: str = ""
    required: bool = False
    advanced: bool = False
    show_if: dict | None = None  # {field: value}
    min: float | None = None
    max: float | None = None

    def to_dict(self):
        d = {"key": self.key, "label": self.label, "type": self.type, "default": self.default,
             "placeholder": self.placeholder, "help": self.help, "required": self.required,
             "advanced": self.advanced}
        if self.options:
            d["options"] = self.options
        if self.show_if:
            d["show_if"] = self.show_if
        if self.min is not None:
            d["min"] = self.min
        if self.max is not None:
            d["max"] = self.max
        return d


@dataclass
class PortSpec:
    key: str
    label: str
    kind: str = "data"  # data | branch (branch = exec/conditional output)
    data_type: str = "any"  # any, text, number, boolean, list, object, date
    desc: str = ""

    def to_dict(self):
        return {"key": self.key, "label": self.label, "kind": self.kind,
                "data_type": self.data_type, "desc": self.desc}


@dataclass
class NodeSpec:
    type: str
    category: str
    title: str
    description: str
    icon: str
    fields: list = field(default_factory=list)
    outputs: list = field(default_factory=list)  # data outputs + branches
    inputs: list = field(default_factory=list)  # data inputs
    entry: bool = False  # گره شروع‌کننده (Trigger)
    advanced: bool = False  # در حالت Simple پنهان می‌شود
    requires: str = ""
    keywords: str = ""
    schema_version: int = SCHEMA_VERSION

    def branches(self):
        return [p for p in self.outputs if p.kind == "branch"]

    def data_outputs(self):
        return [p for p in self.outputs if p.kind == "data"]

    def defaults(self):
        return {f.key: f.default for f in self.fields}

    def to_dict(self):
        return {
            "type": self.type, "category": self.category, "title": self.title,
            "description": self.description, "icon": self.icon,
            "fields": [f.to_dict() for f in self.fields],
            "outputs": [p.to_dict() for p in self.outputs],
            "inputs": [p.to_dict() for p in self.inputs],
            "entry": self.entry, "advanced": self.advanced, "requires": self.requires,
            "keywords": self.keywords, "schema_version": self.schema_version,
        }


class ConfigError(ValueError):
    """خطای پیکربندی قابل نمایش به کاربر."""
