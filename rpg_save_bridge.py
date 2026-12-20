from __future__ import annotations
import dataclasses, hashlib, hmac, json, os, zlib
from typing import Dict, List
from rpg_core import Character, Currency, EquipSlot, GreaterClassProgress, Item, PartySave, Quest, QuestType, Rarity, SaveManager
from rpg_persistence_migrations import migrate_save_container

_QUEST_FIELDS = {f.name for f in dataclasses.fields(Quest)}

def _hydrate_quest(q: dict) -> Quest:
    base = {k: v for k, v in q.items() if k in _QUEST_FIELDS}
    base["quest_type"] = QuestType(base["quest_type"])
    base["rarity"] = Rarity(base["rarity"])
    return Quest(**base)

class MigratingSaveManager(SaveManager):
    def _load_all(self) -> Dict[str, dict]:
        if not os.path.exists(self.path):
            return {}
        raw = open(self.path, "rb").read()
        if len(raw) < 32:
            raise ValueError("Corrupted save file.")
        digest, payload = raw[:32], raw[32:]
        expected = hmac.new(self.secret_key, payload, hashlib.sha256).digest()
        if not hmac.compare_digest(digest, expected):
            raise ValueError("Save integrity check failed.")
        data = json.loads(zlib.decompress(payload).decode("utf-8"))
        return migrate_save_container(data)

    def load_party(self, key: str) -> PartySave:
        data = self._load_all()
        if key not in data:
            raise KeyError(f"Party not found: {key}")
        raw = data[key]
        members: List[Character] = []
        for m in raw["members"]:
            eq = {k: (Item(**v) if v is not None else None) for k, v in m.get("equipment", {}).items()}
            gcs = [GreaterClassProgress(**g) for g in m.get("greater_classes", [])]
            m_copy = {**m, "equipment": eq, "greater_classes": gcs}
            m_copy["char_class"] = type(self)._coerce_class(m["char_class"])
            members.append(Character(**m_copy))
        quests = [_hydrate_quest(q) for q in raw.get("active_quests", [])]
        board = [_hydrate_quest(q) for q in raw.get("quest_board", [])]
        inv = [Item(**{**i, "slot": EquipSlot(i["slot"]), "rarity": Rarity(i["rarity"])}) for i in raw.get("inventory", [])]
        return PartySave(
            party_id=raw["party_id"], members=members, wallet=Currency(**raw.get("wallet", {})),
            active_quests=quests, quest_board=board, inventory=inv,
            recipes=raw.get("recipes", []), explored_nodes=raw.get("explored_nodes", ["Starting Town"]),
            tutorial_completed=raw.get("tutorial_completed", False), last_saved_utc=raw.get("last_saved_utc", 0.0),
        )

    @staticmethod
    def _coerce_class(val):
        from rpg_core import ClassName
        return val if isinstance(val, ClassName) else ClassName(val)
