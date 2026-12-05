"""Synthetic review data for LOCAL Owner Studio verification only: placeholder text, no language data.

Refuses unless the database is named siamsil_studio and the dictionary is empty. Creates 40 entries and 70 senses, then
uses the Review Center repository to approve, reject, defer, edit (stale approvals) and put senses in review, so every
state the Studio shows is produced by the real code. Run from backend/ with SIAMSIL_DATABASE_URL set.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import get_database_engine
from dictionary.review_repository import DictionaryReviewRepository
from models import DictionaryEntry, DictionaryEquivalent, DictionarySense, DictionarySource, User

engine = get_database_engine()
assert engine.url.database == "siamsil_studio"
with Session(engine) as s:
    assert s.scalar(select(DictionarySense.id).limit(1)) is None
    s.add(DictionarySource(id="synthetic_src", title="Synthetic source (placeholder)", file_name="synthetic.x", sha256="a" * 64,
                           rights_key="synthetic", rights={"status": "needs_review", "display": "needs_review", "note": "internal"}, records=60))
    n = 0
    for e in range(1, 41):
        s.add(DictionaryEntry(id=f"ZE-{800000+e}", headword=f"headword-{e:03d}", match_key=f"headword-{e:03d}", part_of_speech="n." if e % 3 else "v.",
                              pos_key="n." if e % 3 else "v.", entry_type="word"))
    s.flush()
    for e in range(1, 41):
        for k in (1, 2):
            if n >= 60 and k == 2: continue
            n += 1
            sid = f"ZS-{800000+n}"
            s.add(DictionarySense(id=sid, entry_id=f"ZE-{800000+e}", source_id="synthetic_src", source_record_id=sid, sense_number=k,
                                  definition_en=f"Placeholder definition {n}", usage_tier="A" if n % 2 else "B", raw={"synthetic": True}))
            s.flush()
            s.add(DictionaryEquivalent(sense_id=sid, language="ctd", kind="equivalent", position=1, text=f"ZOMI_PLACEHOLDER_{n}"))
    owner = User(display_name="Synthetic owner")
    s.add(owner); s.flush()
    s.commit()
with Session(engine) as s:
    repo = DictionaryReviewRepository(s)
    def st(i): return repo.state(f"ZS-{800000+i}")
    for i in range(1, 9):   # approved
        x = st(i); repo.decide_sense(f"ZS-{800000+i}", "approve", expected_row_version=x.row_version, expected_content_hash=x.content_hash)
    for i in (1, 2):        # approved then edited => stale
        x = st(i); repo.edit_sense(f"ZS-{800000+i}", {"definition_en": f"Edited placeholder {i}"}, expected_row_version=x.row_version, expected_content_hash=x.content_hash)
    for i in range(9, 13):  # rejected
        x = st(i); repo.decide_sense(f"ZS-{800000+i}", "reject", expected_row_version=x.row_version, expected_content_hash=x.content_hash, reason="placeholder reason")
    for i in range(13, 17): # deferred
        x = st(i); repo.decide_sense(f"ZS-{800000+i}", "defer", expected_row_version=x.row_version, expected_content_hash=x.content_hash, reason="placeholder")
    for i in range(17, 21): # in review (edited)
        x = st(i); repo.edit_sense(f"ZS-{800000+i}", {"domain": "placeholder-domain"}, expected_row_version=x.row_version, expected_content_hash=x.content_hash)
    s.commit()
print("seeded")
