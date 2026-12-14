"""YALNIZCA ARAYÜZ TESTİ İÇİN: değerlendirme etiketlerinden eşleştirme yapar.

Uygulamanın gerçek yöntemi değildir; GIP_UI_TEST=1 ile açılır ve arayüzde kırmızı
"UI TESTİ" etiketiyle görünür. Amacı, BİLGE'ye erişilemeyen ortamda kart güncelleme
akışını ve yerleşimi doğrulamaktır. Skor üretmez (aynı grup: 1, değilse 0).
"""
import json
from pathlib import Path

_GOLD = Path(__file__).resolve().parent.parent / "data" / "labels" / "gold_groups.json"


class OracleMatcher:
    key = "test"
    label = "UI testi"

    def prepare(self, emails):
        gold = json.loads(_GOLD.read_text(encoding="utf-8"))
        self.group = {e: g for split in ("dev", "test") for g, ms in gold[split].items() for e in ms}

    def sim(self, a, b):
        return 1.0 if self.group.get(a) == self.group.get(b) else 0.0
