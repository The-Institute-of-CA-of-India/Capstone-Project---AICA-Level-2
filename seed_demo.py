import sqlite3
from pathlib import Path
with sqlite3.connect(Path(__file__).parent/'demo.db') as db:
    db.execute('CREATE TABLE IF NOT EXISTS enquiries (id INTEGER PRIMARY KEY, name TEXT, service TEXT, summary TEXT, status TEXT, target TEXT)')
    if not db.execute('SELECT COUNT(*) FROM enquiries').fetchone()[0]:
        db.executemany('INSERT INTO enquiries(name,service,summary,status,target) VALUES(?,?,?,?,?)',[('Demo Client A','ITR','Salary income','Awaiting documents','2027-01-15'),('Example Traders','GST','Monthly records','Under CA review','2027-01-20')])
print('Demo database ready.')
