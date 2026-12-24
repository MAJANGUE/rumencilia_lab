"""RumenCilia Lab: morfometria exploratoria, nao identificacao automatica validada."""
import csv
import io
import json
import math
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, Response, abort, jsonify, render_template_string, request, send_file
from PIL import Image, UnidentifiedImageError

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('RUMENCILIA_DATA', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / 'registos.sqlite3'
HOSTS = {'ovino', 'caprino', 'bovino', 'bufalo'}
GENERA = ['Entodinium', 'Diplodinium', 'Eudiplodinium', 'Epidinium', 'Ophryoscolex', 'Isotricha', 'Dasytricha', 'Metadinium', 'Diploplastron', 'Outro', 'Indeterminado']
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 24_000_000


def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS imagens (
          id TEXT PRIMARY KEY, data_utc TEXT NOT NULL, amostra TEXT NOT NULL,
          hospedeiro TEXT NOT NULL, escala REAL NOT NULL, modo TEXT NOT NULL,
          ficheiro TEXT NOT NULL, anotado TEXT NOT NULL, observacoes TEXT NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS organismos (
          id INTEGER PRIMARY KEY AUTOINCREMENT, imagem_id TEXT NOT NULL,
          indice INTEGER NOT NULL, genero TEXT NOT NULL DEFAULT 'Indeterminado',
          especie TEXT NOT NULL DEFAULT '', validado INTEGER NOT NULL DEFAULT 0,
          comprimento_um REAL NOT NULL, largura_um REAL NOT NULL,
          area_um2 REAL NOT NULL, perimetro_um REAL NOT NULL,
          circularidade REAL NOT NULL, razao_eixos REAL NOT NULL,
          solidez REAL NOT NULL, diametro_eq_um REAL NOT NULL,
          FOREIGN KEY(imagem_id) REFERENCES imagens(id))''')


init_db()


def finite_float(value, name, minimum, maximum):
    try:
        number = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{name}: número inválido')
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValueError(f'{name}: valor fora de [{minimum}, {maximum}]')
    return number


def segment(image, um_px, mode, min_area_um2):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    method = cv2.THRESH_BINARY_INV if mode == 'escuro' else cv2.THRESH_BINARY
    _, mask = cv2.threshold(gray, 0, 255, method | cv2.THRESH_OTSU)
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    annotated = image.copy()
    results = []
    h, w = gray.shape
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        area_px = cv2.contourArea(contour)
        if area_px * um_px ** 2 < min_area_um2 or len(contour) < 5:
            continue
        x, y, bw, bh = cv2.boundingRect(contour)
        if x <= 1 or y <= 1 or x + bw >= w - 1 or y + bh >= h - 1:
            continue  # objectos truncados na margem
        per_px = cv2.arcLength(contour, True)
        if per_px <= 0:
            continue
        _, axes, _ = cv2.fitEllipse(contour)
        major, minor = sorted(axes, reverse=True)
        if minor <= 0:
            continue
        hull_area = cv2.contourArea(cv2.convexHull(contour))
        idx = len(results) + 1
        metrics = {
            'indice': idx,
            'comprimento_um': round(major * um_px, 3),
            'largura_um': round(minor * um_px, 3),
            'area_um2': round(area_px * um_px ** 2, 3),
            'perimetro_um': round(per_px * um_px, 3),
            'circularidade': round(min(1., 4 * math.pi * area_px / per_px ** 2), 4),
            'razao_eixos': round(major / minor, 4),
            'solidez': round(min(1., area_px / hull_area), 4) if hull_area else 0.,
            'diametro_eq_um': round(math.sqrt(4 * area_px / math.pi) * um_px, 3),
        }
        results.append(metrics)
        cv2.drawContours(annotated, [contour], -1, (40, 220, 80), 2)
        cv2.putText(annotated, str(idx), (x, max(15, y - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, .55, (20, 20, 255), 2)
        if idx >= 500:
            break
    return annotated, results


HTML = '''<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RúmenCilia Lab</title><style>
body{font:16px system-ui;background:#eef5f3;color:#17352d;margin:0}header{background:#124c3d;color:white;padding:22px}main{max-width:1150px;margin:auto;padding:18px}.card{background:white;border-radius:12px;padding:20px;margin:14px 0;box-shadow:0 2px 8px #0001}label{display:block;margin:12px 0}input,select,button,textarea{padding:10px;border:1px solid #a9b9b3;border-radius:7px;max-width:100%;box-sizing:border-box}button{background:#14795c;color:white;cursor:pointer}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}img{max-width:100%;height:auto} .scroll{overflow-x:auto}.warn{background:#fff3d6;padding:12px;border-radius:8px}small{color:#49675f}</style></head><body><header><h1>🔬 RúmenCilia Lab</h1><p>Deteção exploratória, morfometria e curadoria taxonómica dos ciliados ruminais</p></header><main>
<section class="card"><h2>1. Nova análise</h2><p class="warn">A segmentação deteta objectos candidatos, não confirma que sejam ciliados. A identificação taxonómica requer revisão especializada.</p>
<form action="/analisar" method="post" enctype="multipart/form-data">
<label>Microfotografia (PNG/JPEG) <input type="file" name="imagem" accept="image/png,image/jpeg" required></label>
<label>Código da amostra <input name="amostra" maxlength="100" required></label>
<label>Hospedeiro <select name="hospedeiro">{% for h in hosts %}<option value="{{h}}">{{h|capitalize}}</option>{% endfor %}</select></label>
<label>Escala calibrada (micrómetros por pixel) <input name="um_px" type="number" min="0.00001" max="100" step="any" required placeholder="Ex.: 0.25"></label>
<small>Calibrar com micrómetro de platina na mesma configuração óptica; não introduzir apenas a ampliação.</small>
<label>Objectos <select name="modo"><option value="escuro">Escuros sobre fundo claro</option><option value="claro">Claros sobre fundo escuro</option></select></label>
<label>Área mínima (µm²) <input name="min_area" type="number" value="100" min="0.01" max="1000000" step="any" required></label>
<label>Observações <textarea name="observacoes" maxlength="2000"></textarea></label><button>Analisar e guardar</button></form></section>
<section class="card"><h2>2. Histórico</h2><div class="scroll"><table><tr><th>Data UTC</th><th>Amostra</th><th>Hospedeiro</th><th>Candidatos</th><th>Resultados</th></tr>{% for r in rows %}<tr><td>{{r['data_utc']}}</td><td>{{r['amostra']}}</td><td>{{r['hospedeiro']}}</td><td>{{r['n']}}</td><td><a href="/resultado/{{r['id']}}">Abrir</a></td></tr>{% endfor %}</table></div></section>
<section class="card"><h2>3. Exportação</h2><a href="/exportar.csv">Descarregar CSV completo</a> · <a href="/api/registos">API JSON</a></section></main></body></html>'''

RESULT = '''<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Resultados</title><style>body{font:15px system-ui;margin:20px auto;max-width:1200px;padding:0 15px;color:#183a31}img{max-width:100%}table{border-collapse:collapse;font-size:13px}td,th{border:1px solid #ccc;padding:7px}input,select,button{padding:6px} .scroll{overflow-x:auto}</style></head><body><a href="/">← Início</a><h1>Amostra {{img['amostra']}}</h1><p>Hospedeiro: {{img['hospedeiro']}} | Escala: {{img['escala']}} µm/px | Candidatos: {{items|length}}</p><p><strong>Atenção:</strong> nenhum género ou espécie é inferido automaticamente.</p><img src="/imagem/{{img['id']}}" alt="Contornos numerados"><h2>Revisão taxonómica</h2><div class="scroll"><table><tr><th>ID</th><th>Compr. µm</th><th>Larg. µm</th><th>Área µm²</th><th>Perím. µm</th><th>Circular.</th><th>Razão</th><th>Solidez</th><th>Género e espécie</th></tr>{% for o in items %}<tr><td>{{o['indice']}}</td><td>{{o['comprimento_um']}}</td><td>{{o['largura_um']}}</td><td>{{o['area_um2']}}</td><td>{{o['perimetro_um']}}</td><td>{{o['circularidade']}}</td><td>{{o['razao_eixos']}}</td><td>{{o['solidez']}}</td><td><form method="post" action="/classificar/{{o['id']}}"><select name="genero">{% for g in genera %}<option value="{{g}}" {% if o['genero']==g %}selected{% endif %}>{{g}}</option>{% endfor %}</select><input name="especie" maxlength="100" placeholder="Epíteto específico" value="{{o['especie']}}"><label><input type="checkbox" name="validado" {% if o['validado'] %}checked{% endif %}>Confirmado</label><button>Guardar</button></form></td></tr>{% endfor %}</table></div><p><a href="/exportar.csv">Exportar CSV</a></p></body></html>'''


@app.get('/')
def home():
    with connect() as c:
        rows = c.execute('''SELECT i.*, COUNT(o.id) AS n FROM imagens i LEFT JOIN organismos o ON o.imagem_id=i.id GROUP BY i.id ORDER BY i.data_utc DESC LIMIT 100''').fetchall()
    return render_template_string(HTML, hosts=sorted(HOSTS), rows=rows)


@app.post('/analisar')
def analyze():
    try:
        sample = request.form.get('amostra', '').strip()[:100]
        host = request.form.get('hospedeiro', '')
        mode = request.form.get('modo', '')
        if not sample or host not in HOSTS or mode not in ('claro', 'escuro'):
            raise ValueError('Metadados inválidos')
        um_px = finite_float(request.form.get('um_px'), 'Escala', .00001, 100)
        min_area = finite_float(request.form.get('min_area'), 'Área mínima', .01, 1e6)
        upload = request.files.get('imagem')
        if not upload or not upload.filename or Path(upload.filename).suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise ValueError('É necessário enviar PNG ou JPEG')
        raw = upload.read()
        if not raw:
            raise ValueError('Imagem vazia')
        try:
            pil = Image.open(io.BytesIO(raw))
            if pil.format not in ('PNG', 'JPEG'):
                raise ValueError('Formato não permitido')
            pil.load()
            rgb = np.asarray(pil.convert('RGB'))
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise ValueError('Imagem inválida ou excessivamente grande') from exc
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        annotated, measurements = segment(bgr, um_px, mode, min_area)
        ok, encoded = cv2.imencode('.png', annotated)
        if not ok:
            raise ValueError('Falha ao codificar imagem')
        uid = uuid.uuid4().hex
        (DATA / f'{uid}.png').write_bytes(encoded.tobytes())
        with connect() as c:
            c.execute('INSERT INTO imagens VALUES (?,?,?,?,?,?,?,?,?)', (uid, datetime.now(timezone.utc).isoformat(), sample, host, um_px, mode, f'{uid}.png', 'automatico_nao_validado', request.form.get('observacoes', '')[:2000]))
            for m in measurements:
                c.execute('''INSERT INTO organismos(imagem_id,indice,comprimento_um,largura_um,area_um2,perimetro_um,circularidade,razao_eixos,solidez,diametro_eq_um) VALUES (?,?,?,?,?,?,?,?,?,?)''', (uid, *[m[k] for k in ('indice','comprimento_um','largura_um','area_um2','perimetro_um','circularidade','razao_eixos','solidez','diametro_eq_um')]))
        return __import__('flask').redirect('/resultado/' + uid)
    except ValueError as exc:
        return jsonify(erro=str(exc)), 400


@app.get('/resultado/<uid>')
def result(uid):
    with connect() as c:
        img = c.execute('SELECT * FROM imagens WHERE id=?', (uid,)).fetchone()
        items = c.execute('SELECT * FROM organismos WHERE imagem_id=? ORDER BY indice', (uid,)).fetchall()
    if not img:
        abort(404)
    return render_template_string(RESULT, img=img, items=items, genera=GENERA)


@app.get('/imagem/<uid>')
def image(uid):
    if len(uid) != 32 or not all(ch in '0123456789abcdef' for ch in uid):
        abort(404)
    path = DATA / f'{uid}.png'
    if not path.is_file():
        abort(404)
    return send_file(path, mimetype='image/png')


@app.post('/classificar/<int:oid>')
def classify(oid):
    genre = request.form.get('genero', '')
    species = request.form.get('especie', '').strip()
    if genre not in GENERA or len(species) > 100 or (species and not all(c.isalpha() or c in ' -' for c in species)):
        return jsonify(erro='Taxonomia inválida'), 400
    validated = int(request.form.get('validado') == 'on' and genre != 'Indeterminado')
    with connect() as c:
        row = c.execute('SELECT imagem_id FROM organismos WHERE id=?', (oid,)).fetchone()
        if not row:
            abort(404)
        c.execute('UPDATE organismos SET genero=?, especie=?, validado=? WHERE id=?', (genre, species, validated, oid))
    return __import__('flask').redirect('/resultado/' + row['imagem_id'])


@app.get('/api/registos')
def api():
    with connect() as c:
        rows = c.execute('SELECT i.amostra,i.hospedeiro,i.escala,i.data_utc,o.* FROM organismos o JOIN imagens i ON i.id=o.imagem_id ORDER BY i.data_utc DESC LIMIT 10000').fetchall()
    return jsonify([dict(r) for r in rows])


@app.get('/exportar.csv')
def export():
    with connect() as c:
        cur = c.execute('SELECT i.amostra,i.hospedeiro,i.escala,i.data_utc,o.* FROM organismos o JOIN imagens i ON i.id=o.imagem_id ORDER BY i.data_utc DESC')
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([x[0] for x in cur.description])
        for row in cur:
            writer.writerow([("'" + v if isinstance(v, str) and v.startswith(('=', '+', '-', '@')) else v) for v in row])
    return Response('\ufeff' + output.getvalue(), mimetype='text/csv; charset=utf-8', headers={'Content-Disposition':'attachment; filename=rumencilia_resultados.csv'})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
