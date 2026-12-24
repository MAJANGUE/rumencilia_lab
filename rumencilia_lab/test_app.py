import io
import cv2
import numpy as np
from app import app, segment

def test_ellipse():
    im = np.full((400, 400, 3), 255, dtype=np.uint8)
    cv2.ellipse(im, (200, 200), (60, 30), 0, 0, 360, (0,0,0), -1)
    _, objects = segment(im, 0.5, 'escuro', 10)
    assert len(objects) == 1
    assert 55 < objects[0]['comprimento_um'] < 65
    assert 25 < objects[0]['largura_um'] < 35

def test_home():
    assert app.test_client().get('/').status_code == 200
