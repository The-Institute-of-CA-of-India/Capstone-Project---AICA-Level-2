"""Smart Manager entry point.

  SmartManager.exe                      -> start the application
  SmartManager.exe --selftest FILE...   -> headless check: extract FILE(s) into a temp
                                           database and print what was found (no GUI)
"""
import multiprocessing
import sys


def selftest(files):
    import tempfile
    from pathlib import Path
    from smart_manager.extractor import OCR
    from smart_manager.services import DocumentService
    svc = DocumentService(Path(tempfile.mkdtemp()))
    for r in svc.ingest_many(files):
        print(r.status, r.seq_no, r.message)
    for d in svc.list_documents():
        print(d["seq_no"], d["bill_no"], d["bill_date"], d["vendor"], d["amount"], d["tds"], d["method"])
    print("OCR engine:", OCR.name)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2:])
    else:
        from smart_manager.ui import run
        run()
