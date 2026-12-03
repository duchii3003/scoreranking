from pathlib import Path
from flask import send_from_directory
from api.index import app

@app.get('/')
def index_page():
    return send_from_directory(Path(__file__).resolve().parent / 'public', 'index.html')

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
