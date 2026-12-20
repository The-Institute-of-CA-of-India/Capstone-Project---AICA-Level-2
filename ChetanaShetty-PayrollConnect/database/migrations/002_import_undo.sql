-- What each import created, so that "Delete this import" can remove exactly that data.
-- JSON: {"runs_created": [run ids], "rows_written": {"run id": [employee ids]},
--        "employees_created": [employee ids], "submission_hash": "..."}
ALTER TABLE import_history ADD COLUMN undo_info TEXT;
