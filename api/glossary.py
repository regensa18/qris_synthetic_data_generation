"""Plain-language explanations of every request param, for a static help page in the FE.

This is the one place the API returns display text (README: everything else is structured
data). Only the words live here. Defaults and min/max are read from the pydantic schemas
and generator.py, so they can't drift from what the API actually accepts.
tests/test_glossary.py fails if a request field has no entry here.
"""
import datetime
from typing import Any, Literal

from annotated_types import Ge, Gt, Le, Lt
from pydantic import BaseModel

import generator as g
from api import catalog
from api.schemas import (AdvancedParams, EventParams, GeneralParams, MerchantIdentity, Pattern,
                         Seasonal, Shock, Volume)

Lang = Literal["id", "en"]
T = dict[str, str]   # {"id": ..., "en": ...}

# --- sections: title + intro, and which model's fields they list ------------------------------

SECTIONS: list[dict[str, Any]] = [
    {"key": "general", "model": GeneralParams, "prefix": "general",
     "title": {"id": "Pengaturan umum", "en": "General settings"},
     "description": {"id": "Profil dasar usaha yang dibuat. Wajib diisi.",
                     "en": "The basic profile of the merchant to generate. Required."}},
    {"key": "shock", "model": Shock, "prefix": "general.shock",
     "title": {"id": "Usaha tutup sementara (opsional)", "en": "Temporary closure (optional)"},
     "description": {"id": "Meniru kejadian yang membuat usaha berhenti berjualan, misalnya kebakaran, "
                           "renovasi, atau pemilik sakit. Tidak bisa dipakai untuk usaha musiman/bazar.",
                     "en": "Simulates an event that stops the business from selling, such as a fire, "
                           "renovation or the owner falling ill. Not available for event-based merchants."}},
    {"key": "identity", "model": MerchantIdentity, "prefix": "advanced.merchant",
     "title": {"id": "Identitas usaha", "en": "Merchant identity"},
     "description": {"id": "Nama dan kode usaha yang muncul di data. Hanya untuk tampilan; tidak "
                           "mempengaruhi angka transaksi.",
                     "en": "The name and code shown in the data. Display only; does not change the numbers."}},
    {"key": "seed", "model": AdvancedParams, "prefix": "advanced", "only": ["seed"],
     "title": {"id": "Kode acak (seed)", "en": "Random seed"},
     "description": {"id": "Data dibuat secara acak. Seed membuat hasilnya bisa diulang persis sama.",
                     "en": "Data is generated randomly. A seed makes the result repeatable."}},
    {"key": "volume", "model": Volume, "prefix": "advanced.volume",
     "title": {"id": "Omzet dan jumlah transaksi", "en": "Revenue and transaction volume"},
     "description": {"id": "Besarnya usaha. Jika dikosongkan, mengikuti skala usaha yang dipilih.",
                     "en": "How big the business is. Left empty, it follows the chosen business scale."}},
    {"key": "pattern", "model": Pattern, "prefix": "advanced.pattern",
     "title": {"id": "Pola omzet", "en": "Revenue pattern"},
     "description": {"id": "Bentuk naik-turunnya omzet dari waktu ke waktu. Jika diisi, label "
                           "'perkiraan kelayakan' menjadi 'tidak diketahui', karena polanya tidak lagi "
                           "sesuai dengan jenis pola yang dipilih.",
                     "en": "The shape of revenue over time. When set, the expected-eligibility label "
                           "becomes 'unknown', because the data no longer matches the chosen archetype."}},
    {"key": "seasonal", "model": Seasonal, "prefix": "advanced.pattern.seasonal",
     "title": {"id": "Puncak musiman", "en": "Seasonal peak"},
     "description": {"id": "Lonjakan omzet di sekitar satu tanggal, misalnya menjelang Lebaran.",
                     "en": "A revenue bump around one date, for example before Eid (Lebaran)."}},
    {"key": "holidays", "model": AdvancedParams, "prefix": "advanced", "only": ["holidays"],
     "title": {"id": "Hari libur", "en": "Holidays"},
     "description": {"id": "Tanggal merah atau cuti bersama yang diperlakukan seperti akhir pekan.",
                     "en": "Public holidays treated like weekend days."}},
    {"key": "event", "model": EventParams, "prefix": "advanced.event",
     "title": {"id": "Usaha bazar / event", "en": "Event-based merchant"},
     "description": {"id": "Hanya untuk pola 'bazar/event': usaha yang hanya berjualan saat ada acara "
                           "dan tutup di hari lain.",
                     "en": "Only for the event-based archetype: a business that only sells during events "
                           "and is closed on other days."}},
]

# --- one entry per request field (path = where it sits in the request body) -------------------

FIELDS: dict[str, dict[str, Any]] = {
    "general.archetype": {
        "label": {"id": "Pola usaha", "en": "Archetype"},
        "description": {"id": "Gambaran umum perjalanan omzet selama periode data.",
                        "en": "The overall story of the merchant's revenue over the period."},
        "values": "archetypes"},
    "general.business_type": {
        "label": {"id": "Jenis usaha", "en": "Business type"},
        "description": {"id": "Menentukan nama usaha dan kode MCC (kategori merchant) di data.",
                        "en": "Sets the business name and MCC (merchant category code) in the data."},
        "values": "business_types"},
    "general.scale": {
        "label": {"id": "Skala usaha", "en": "Business scale"},
        "description": {"id": "Kelas usaha mikro, kecil, atau menengah. Menentukan omzet harian dan "
                              "jumlah transaksi rata-rata.",
                        "en": "Micro, small or medium enterprise. Sets the typical daily revenue and "
                              "number of transactions."},
        "values": "scales"},
    "general.location_type": {
        "label": {"id": "Lokasi usaha", "en": "Location type"},
        "description": {"id": "Mempengaruhi perbedaan omzet hari kerja dan akhir pekan.",
                        "en": "Shapes the difference between weekday and weekend revenue."},
        "values": "location_types"},
    "general.days": {
        "label": {"id": "Lama periode", "en": "Period length"}, "unit": {"id": "hari", "en": "days"},
        "description": {"id": "Berapa hari riwayat transaksi yang dibuat. 365 = satu tahun.",
                        "en": "How many days of transaction history to generate. 365 = one year."}},
    "general.start_date": {
        "label": {"id": "Tanggal mulai", "en": "Start date"},
        "description": {"id": "Hari pertama data. Tanggal akhir = tanggal mulai + lama periode - 1.",
                        "en": "The first day of data. End date = start date + period length - 1."}},
    "general.shock": {
        "label": {"id": "Tutup sementara", "en": "Closure"},
        "description": {"id": "Lihat bagian 'Usaha tutup sementara'.",
                        "en": "See the 'Temporary closure' section."}},
    "general.shock.date": {
        "label": {"id": "Tanggal mulai tutup", "en": "Closure date"},
        "description": {"id": "Hari pertama usaha tutup. Harus di dalam periode data.",
                        "en": "The first closed day. Must fall inside the period."}},
    "general.shock.duration_days": {
        "label": {"id": "Lama tutup", "en": "Closure length"}, "unit": {"id": "hari", "en": "days"},
        "description": {"id": "Berapa hari usaha tidak ada transaksi sama sekali.",
                        "en": "How many days the business has no transactions at all."}},
    "general.shock.recovery": {
        "label": {"id": "Kondisi setelah buka lagi", "en": "Recovery"},
        "description": {"id": "Bagaimana omzet setelah masa tutup selesai.",
                        "en": "What revenue looks like after the closure ends."},
        "values": "shock_recoveries"},
    "advanced.merchant.merchant_id": {
        "label": {"id": "Kode merchant", "en": "Merchant ID"},
        "description": {"id": "Kode unik usaha, juga dipakai sebagai nama file CSV. Hanya huruf, angka, "
                              "'-' dan '_'.",
                        "en": "The merchant's unique code, also the CSV filename. Letters, digits, '-' "
                              "and '_' only."},
        "example": "SYN-DEMO-001"},
    "advanced.merchant.business_name": {
        "label": {"id": "Nama usaha", "en": "Business name"},
        "description": {"id": "Nama yang tampil di data dan di profil calon debitur.",
                        "en": "The name shown in the data and in the applicant profile."},
        "example": "Kopi Pak Budi"},
    "advanced.seed": {
        "label": {"id": "Seed", "en": "Seed"},
        "description": {"id": "Angka bebas. Permintaan yang sama dengan seed yang sama selalu "
                              "menghasilkan data yang persis sama. Kosongkan untuk hasil acak tiap kali.",
                        "en": "Any number. The same request with the same seed always gives exactly "
                              "the same data. Leave empty for a different result every time."},
        "example": 42},
    "advanced.volume.base_daily_revenue": {
        "label": {"id": "Omzet harian normal", "en": "Normal daily revenue"}, "unit": {"id": "Rp", "en": "IDR"},
        "description": {"id": "Rata-rata omzet pada hari biasa, sebelum efek lokasi, tren, dan musim.",
                        "en": "Average revenue on an ordinary day, before location, trend and seasonal "
                              "effects."},
        "default_note": {"id": "Mengikuti skala usaha.", "en": "Follows the business scale."},
        "example": 1_200_000},
    "advanced.volume.mean_tx_per_day": {
        "label": {"id": "Transaksi per hari", "en": "Transactions per day"},
        "description": {"id": "Rata-rata jumlah pembayaran QRIS per hari buka. Jumlah aslinya "
                              "berbeda-beda tiap hari di sekitar angka ini.",
                        "en": "Average number of QRIS payments per open day. The actual count varies "
                              "around this number from day to day."},
        "default_note": {"id": "Mengikuti skala usaha.", "en": "Follows the business scale."},
        "example": 35},
    "advanced.volume.amount_spread_sigma": {
        "label": {"id": "Variasi nilai transaksi", "en": "Transaction amount spread"},
        "description": {"id": "Seberapa beda nilai tiap transaksi dalam sehari. 0 = semua sama besar; "
                              "makin besar = kebanyakan kecil dengan sesekali transaksi besar.",
                        "en": "How different payments within a day are. 0 = all equal; higher = mostly "
                              "small with the occasional large one."}},
    "advanced.pattern.trend_slope": {
        "label": {"id": "Tren omzet", "en": "Revenue trend"}, "unit": {"id": "per hari", "en": "per day"},
        "description": {"id": "Perubahan omzet harian yang terus bertambah. 0,001 = naik 0,1% per hari "
                              "(sekitar +44% setahun); -0,001 = turun sekitar 31% setahun; 0 = datar.",
                        "en": "Compounding daily change in revenue. 0.001 = +0.1% a day (about +44% a "
                              "year); -0.001 = about -31% a year; 0 = flat."},
        "default_note": {"id": "Mengikuti pola usaha.", "en": "Follows the archetype."},
        "example": 0.001},
    "advanced.pattern.noise_sigma": {
        "label": {"id": "Naik-turun harian", "en": "Daily volatility"},
        "description": {"id": "Seberapa acak omzet dari hari ke hari. 0,08 = cukup stabil; 0,45 = "
                              "sangat tidak menentu.",
                        "en": "How much revenue jumps around from day to day. 0.08 = fairly stable; "
                              "0.45 = very erratic."},
        "default_note": {"id": "Mengikuti pola usaha.", "en": "Follows the archetype."},
        "example": 0.12},
    "advanced.pattern.seasonal": {
        "label": {"id": "Puncak musiman", "en": "Seasonal peak"},
        "description": {"id": "Lihat bagian 'Puncak musiman'.", "en": "See the 'Seasonal peak' section."}},
    "advanced.pattern.seasonal.peak_date": {
        "label": {"id": "Tanggal puncak", "en": "Peak date"},
        "description": {"id": "Hari dengan omzet tertinggi, misalnya hari Lebaran tahun itu. Harus di "
                              "dalam periode data.",
                        "en": "The day of highest revenue, for example that year's Eid. Must fall "
                              "inside the period."},
        "example": "2025-03-31"},
    "advanced.pattern.seasonal.amplitude": {
        "label": {"id": "Besar lonjakan", "en": "Peak size"},
        "description": {"id": "Tambahan omzet di hari puncak. 0,5 = +50%; 1 = dua kali lipat.",
                        "en": "Extra revenue on the peak day. 0.5 = +50%; 1 = double."},
        "example": 0.5},
    "advanced.pattern.seasonal.width_days": {
        "label": {"id": "Lebar musim", "en": "Peak width"}, "unit": {"id": "hari", "en": "days"},
        "description": {"id": "Seberapa lama lonjakan terasa sebelum dan sesudah puncak. Makin besar, "
                              "makin landai.",
                        "en": "How long the bump lasts before and after the peak. Larger = more gradual."}},
    "advanced.holidays": {
        "label": {"id": "Daftar hari libur", "en": "Holiday dates"},
        "description": {"id": "Tanggal-tanggal yang omzetnya mengikuti pola akhir pekan sesuai lokasi "
                              "(misalnya lebih ramai di permukiman, lebih sepi di perkantoran).",
                        "en": "Dates whose revenue follows the location's weekend pattern (for example "
                              "busier in residential areas, quieter in office districts)."},
        "example": ["2025-03-31", "2025-04-01"]},
    "advanced.event.n_events": {
        "label": {"id": "Jumlah acara", "en": "Number of events"},
        "description": {"id": "Berapa kali usaha berjualan di acara/bazar selama periode.",
                        "en": "How many events or bazaars the merchant sells at during the period."}},
    "advanced.event.event_revenue": {
        "label": {"id": "Omzet per hari acara", "en": "Revenue per event day"}, "unit": {"id": "Rp", "en": "IDR"},
        "description": {"id": "Rata-rata omzet pada hari ada acara.",
                        "en": "Average revenue on an event day."}},
    "advanced.event.duration_min": {
        "label": {"id": "Lama acara minimal", "en": "Shortest event"}, "unit": {"id": "hari", "en": "days"},
        "description": {"id": "Durasi acara terpendek.", "en": "The shortest an event lasts."}},
    "advanced.event.duration_max": {
        "label": {"id": "Lama acara maksimal", "en": "Longest event"}, "unit": {"id": "hari", "en": "days"},
        "description": {"id": "Durasi acara terpanjang. Jumlah acara x lama maksimal tidak boleh melebihi "
                              "lama periode.",
                        "en": "The longest an event lasts. Number of events x longest event must fit in "
                              "the period."}},
    "advanced.event.noise_sigma": {
        "label": {"id": "Naik-turun omzet acara", "en": "Event-day volatility"},
        "description": {"id": "Seberapa beda omzet antar hari acara.",
                        "en": "How much revenue varies between event days."}},
}

# --- meaning of each allowed value for enum fields --------------------------------------------

VALUES: dict[str, dict[str, dict[str, T]]] = {
    "archetypes": {
        "steady": {"label": {"id": "Stabil", "en": "Steady"},
                   "description": {"id": "Omzet relatif sama sepanjang tahun.",
                                   "en": "Revenue stays about the same all year."}},
        "growing": {"label": {"id": "Bertumbuh", "en": "Growing"},
                    "description": {"id": "Omzet naik perlahan dari waktu ke waktu.",
                                    "en": "Revenue rises gradually over time."}},
        "declining": {"label": {"id": "Menurun", "en": "Declining"},
                      "description": {"id": "Omzet turun perlahan dari waktu ke waktu.",
                                      "en": "Revenue falls gradually over time."}},
        "volatile": {"label": {"id": "Tidak menentu", "en": "Volatile"},
                     "description": {"id": "Omzet naik-turun tajam dari hari ke hari.",
                                     "en": "Revenue swings sharply from day to day."}},
        "seasonal": {"label": {"id": "Musiman", "en": "Seasonal"},
                     "description": {"id": "Omzet stabil dengan lonjakan di sekitar musim ramai "
                                           "(misalnya Lebaran).",
                                     "en": "Steady revenue with a bump around a busy season (e.g. Eid)."}},
        "event_based": {"label": {"id": "Bazar / event", "en": "Event-based"},
                        "description": {"id": "Hanya berjualan saat ada acara; tutup di hari lain.",
                                        "en": "Only sells during events; closed on other days."}},
    },
    "scales": {
        "UMI": {"label": {"id": "Usaha Mikro", "en": "Micro"},
                "description": {"id": "Usaha kecil perorangan, misalnya warung.",
                                "en": "A small one-person business, such as a corner shop."}},
        "UKE": {"label": {"id": "Usaha Kecil", "en": "Small"},
                "description": {"id": "Usaha dengan beberapa karyawan.",
                                "en": "A business with a few employees."}},
        "UME": {"label": {"id": "Usaha Menengah", "en": "Medium"},
                "description": {"id": "Usaha mapan dengan transaksi ramai.",
                                "en": "An established business with many transactions."}},
    },
    "location_types": {
        "residential": {"label": {"id": "Permukiman", "en": "Residential"},
                        "description": {"id": "Sedikit lebih ramai di akhir pekan.",
                                        "en": "A little busier at weekends."}},
        "office_district": {"label": {"id": "Perkantoran", "en": "Office district"},
                            "description": {"id": "Ramai di hari kerja, sepi di akhir pekan.",
                                            "en": "Busy on weekdays, quiet at weekends."}},
        "attraction": {"label": {"id": "Tempat wisata", "en": "Tourist attraction"},
                       "description": {"id": "Jauh lebih ramai di akhir pekan.",
                                       "en": "Much busier at weekends."}},
        "market": {"label": {"id": "Pasar", "en": "Market"},
                   "description": {"id": "Sama ramainya setiap hari.", "en": "Equally busy every day."}},
    },
    "shock_recoveries": {
        "full": {"label": {"id": "Pulih penuh", "en": "Full recovery"},
                 "description": {"id": "Omzet kembali seperti semula.", "en": "Revenue returns to normal."}},
        "partial": {"label": {"id": "Pulih sebagian", "en": "Partial recovery"},
                    "description": {"id": "Omzet hanya kembali sekitar 60% dari semula.",
                                    "en": "Revenue only returns to about 60% of before."}},
        "none": {"label": {"id": "Tidak buka lagi", "en": "No recovery"},
                 "description": {"id": "Usaha tutup sampai akhir periode.",
                                 "en": "The business stays closed until the end of the period."}},
    },
}
# Business types: the Indonesian label comes from generator.py; add an English one and the MCC.
_BUSINESS_EN = {"warung_sembako": "Grocery stall", "fried_chicken_stall": "Fried chicken stall",
                "coffee_shop": "Coffee shop", "photocopy_shop": "Photocopy & print shop",
                "bazaar_vendor": "Bazaar vendor"}
VALUES["business_types"] = {
    key: {"label": {"id": b["label"], "en": _BUSINESS_EN[key]},
          "description": {"id": f"Kode MCC {b['mcc']}.", "en": f"MCC {b['mcc']}."}}
    for key, b in g.BUSINESS_TYPES.items()
}


# --- numbers taken from the schemas / generator ------------------------------------------------

def _numeric_defaults() -> dict[str, Any]:
    adv = catalog.advanced_defaults()
    ev = adv["event"]
    return {
        "advanced.volume.amount_spread_sigma": adv["volume"]["amount_spread_sigma"],
        **{f"advanced.event.{k}": v for k, v in ev.items()},
    }


def _constraints(field) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for m in field.metadata:
        if isinstance(m, Ge):
            out["min"] = m.ge
        elif isinstance(m, Gt):
            out["min"], out["min_exclusive"] = m.gt, True
        elif isinstance(m, Le):
            out["max"] = m.le
        elif isinstance(m, Lt):
            out["max"], out["max_exclusive"] = m.lt, True
    return out


def _json(v: Any) -> Any:
    return v.isoformat() if isinstance(v, datetime.date) else v


def _t(text: T | None, lang: Lang) -> str | None:
    return text[lang] if text else None


def _values(kind: str, lang: Lang) -> list[dict[str, Any]]:
    return [{"key": k, "label": v["label"][lang], "description": v["description"][lang]}
            for k, v in VALUES[kind].items()]


def build(lang: Lang = "id") -> dict[str, Any]:
    numeric_defaults = _numeric_defaults()
    sections = []
    for sec in SECTIONS:
        model: type[BaseModel] = sec["model"]
        fields = []
        for name, field in model.model_fields.items():
            if "only" in sec and name not in sec["only"]:
                continue
            path = f"{sec['prefix']}.{name}"
            text = FIELDS[path]
            default = field.default if field.default is not None and field.is_required() is False else None
            default = numeric_defaults.get(path, default)
            fields.append({
                "path": path,
                "label": _t(text["label"], lang),
                "description": _t(text["description"], lang),
                "unit": _t(text.get("unit"), lang),
                "default": _json(default),
                "default_note": _t(text.get("default_note"), lang),
                "example": text.get("example"),
                "required": field.is_required(),
                **_constraints(field),
                "values": _values(text["values"], lang) if "values" in text else None,
            })
        sections.append({"key": sec["key"], "title": sec["title"][lang],
                         "description": sec["description"][lang], "fields": fields})
    return {"lang": lang, "sections": sections}
