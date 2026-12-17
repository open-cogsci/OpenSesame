#!/usr/bin/env python
# -*- coding:utf-8 -*-
# Probe: does ANY font render bold offscreen? Distinguishes an offscreen
# platform artefact from a real rendering problem. Temporary.
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qtpy import QtGui, QtWidgets  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
fd = QtGui.QFontDatabase


def white_px(family, bold):
    img = QtGui.QImage(300, 50, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor('black'))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    f = QtGui.QFont(family)
    f.setPixelSize(18)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(QtGui.QColor('white'))
    p.drawText(5, 30, 'Hello World')
    p.end()
    return sum(1 for y in range(50) for x in range(300)
               if img.pixelColor(x, y).lightness() > 100)


for fam in ('DejaVu Sans', 'DejaVu Sans Mono', 'Noto Sans', 'Liberation Sans',
            'Droid Sans Mono', 'Roboto Mono [pyrs]'):
    if fam not in fd.families():
        print('%-20s not installed' % fam)
        continue
    print('%-20s normal=%4d bold=%4d  diff=%+d' % (
        fam, white_px(fam, False), white_px(fam, True),
        white_px(fam, True) - white_px(fam, False)))
print('platform:', QtWidgets.QApplication.platformName())
