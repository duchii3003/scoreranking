from pathlib import Path
from flask import abort, send_from_directory
from api.index import app

PUBLIC = Path(__file__).resolve().parent / 'public'
STATIC = {'favicon.svg', 'favicon-32.png', 'apple-touch-icon.png', 'hddh-mark.png'}


@app.get('/')
def index_page():
    return send_from_directory(PUBLIC, 'index.html')


@app.get('/favicon.ico')
def favicon_ico():
    return send_from_directory(PUBLIC, 'favicon-32.png')


@app.get('/<name>')
def static_file(name: str):
    if name not in STATIC:
        abort(404)
    return send_from_directory(PUBLIC, name)


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
