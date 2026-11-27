import psycopg
conn = psycopg.connect(host="127.0.0.1", port=5432, user="sportadmin", password="testpass", dbname="postgres", autocommit=True)
cur = conn.cursor()
cur.execute("SELECT 1 FROM pg_database WHERE datname='sportadmin_acc'")
if not cur.fetchone():
    cur.execute("CREATE DATABASE sportadmin_acc")
    print("created")
else:
    print("exists")