#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Jewellery Invoice Maker App  -  single-file desktop billing software
===============================================================
Stack   : Python 3.9+, PySide6 / Qt (UI, LGPL), SQLite (database), ReportLab (PDF)
Install : pip install PySide6 reportlab
Run     : python jewellery_invoice_maker.py
Self-test (works in .py, .exe and installed copy, no GUI shown):
          python jewellery_invoice_maker.py --selftest

ARCHITECTURE (strictly layered, top to bottom = UI -> logic -> data)
  1. UI LAYER        MainWindow, ItemTable, delegates, dialogs   (PySide6 only)
  2. LOGIC LAYER     BillingService (calculation, GST, validation, numbering,
                     save/edit/delete/search, backup/restore, PDF + print)
                     InvoicePdfRenderer / InvoiceHtmlRenderer (one shared doc model)
  3. DATABASE LAYER  Database (SQLite connection, schema, CRUD, SQL only)
  The UI never touches SQL; BillingService is the only caller of Database.

FOLDERS (auto-created on first run, next to the .py / .exe / installed .exe)
  database/      billing.db
  invoices_pdf/  exported invoice PDFs
  backup/        default backup location
  If the install folder is read-only (e.g. C:\\Program Files without
  permission) the app falls back to %LOCALAPPDATA%\\JewelleryInvoiceMaker.
  Set env var SBM_DATA_DIR to force a different data folder.

BUILD EXE      pyinstaller --noconfirm --onedir --windowed --name JewelleryInvoiceMaker jewellery_invoice_maker.py
               (folder build: dist\\JewelleryInvoiceMaker\\JewelleryInvoiceMaker.exe; recommended for LGPL Qt)
BUILD SETUP    compile JewelleryInvoiceMaker.iss with Inno Setup (provided separately).
"""

import os
import sys
import re
import csv
import json
import smtplib
import ssl
import mimetypes
import threading
from urllib.parse import quote
from email.message import EmailMessage
import html
import base64
import hashlib
import hmac
import shutil
import sqlite3
import zipfile
import subprocess
import traceback
import xml.etree.ElementTree as ET
from urllib.request import pathname2url
from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from xml.sax.saxutils import escape as xml_escape

APP_NAME = "Jewellery Invoice Maker App"
APP_VERSION = "3.0.0"
DB_FILENAME = "billing.db"
USERS_DB_FILENAME = "users.db"
SCHEMA_VERSION = 2

# --------------------------------------------------------------------------
#  ITEM MASTER  (imported from the supplied Excel sheet, "Description" column)
#  Seeded into the database on first run; editable later from "Items" button.
# --------------------------------------------------------------------------
ITEM_MASTER = (
    '2 Stone AM Bracelet',
    '2 stone bracelet',
    '2 stone earring',
    '3 stone earring',
    '3 Stone Pearl Ring',
    '3 stone ring',
    '3Stone earring',
    '4 Stone AM Bracelet',
    'Aga Rs set',
    'Agate chain set',
    'Agate necklace',
    'Agate ring',
    'Agate Rs set',
    'Agate set',
    'Akshar stud',
    'AM Bracelet',
    'AM Cuff',
    'AM Pearl bracelet',
    'AM Pearl Cz Bracelet',
    'AM Pearl cz tassel',
    'AM Pearl earring',
    'AM Ring',
    'AM Stud',
    'AM Zcz ring',
    'Amethyst cuff',
    'Amethyst Pearl set',
    'Bangle',
    'Bangle bracelet',
    'Bar RS pendent set',
    'BAR RS Set',
    'Bar stone chain',
    'Big circle earing',
    'Big Stone Earing',
    'Black cz Tassel',
    'Black long earring',
    'Black stud',
    'Bracelet',
    'Bracelets RS',
    'Brass Bar Bracelet',
    'Brass earring',
    'Brass flower earring',
    'Brass hammer hook',
    'Brass hasli set',
    'Brass hook big',
    'Brass hoops',
    'Brass laef hasli set',
    'Brass set',
    'Brass stud',
    'Bun',
    'Bunch chain',
    'Chain',
    'Chain RS set',
    'Chain set',
    'Charm',
    'Charm bracelet',
    'Charm chain',
    'Charm chain and earring',
    'Charm rs chain',
    'Charm RS set',
    'Charm stone bangle',
    'Charms',
    'Choker',
    'Choker R.S',
    'Choker Set',
    'Circle Earing',
    'Circle spiral earing',
    'Citrin half bangle',
    'Citrine ring',
    'Coin hammer stud',
    'Coin pearl hasli',
    'Coin set',
    'Cow Stud',
    'Cresent pearl earring',
    'Cz pearl earring',
    'CZ pendent set',
    'Cz ring',
    'Cz RS earring',
    'Cz stone earring',
    'Cz stone stud',
    'Cz stud',
    'Delicate cz tassel',
    'Delicate pearl earring',
    'Diamond chandbali',
    'Dolphin set',
    'Double line bracelet',
    'Double Rs bracelet',
    'Dragon RS set',
    'Dragon set',
    'Drop R.S. Earing',
    'Drop Stone earring',
    'Drop stone stud',
    'Drop stud',
    'Druzy pearl earring',
    'Durzy pearl earring',
    'Ear cuff',
    'Ear cuffs',
    'Earcuff',
    'Earcuffs',
    'Earing',
    'Earing pearl',
    'Earings',
    'Earring',
    'Earring enamel',
    'Earrings',
    'Earrings Stud',
    'Enamel earring',
    'Enamel hoops',
    'Enamel wave hoops',
    'Evil eye earring',
    'Expo ring',
    'Expo stud pearl MS',
    'Export Cuff',
    'Flower Earing',
    'Flower RS bangle',
    'Flower RS Stud',
    'Gem stone pendants',
    'Gem stone pendants ss chain',
    'Gem stone stud',
    'Gemstone bracelet',
    'Gen Stone Studs',
    'Green Cuff',
    'Green drop',
    'Green earring',
    'Green flower set',
    'Half bangle cuff',
    'Half Rs bangle',
    'Hammer coin hasli',
    'Hammer hasli',
    'Hammer Stone stud',
    'Hammered coin hasli',
    'Hasli',
    'Hasli Earring',
    'Hasli pearl set',
    'Hasli RS long',
    'Hasli set',
    'Hasli stone',
    'Hasli(without earrings)',
    'Hathphool',
    'Heart Charm chain',
    'Hexagon earings',
    'Hook rs earring',
    'Hoops',
    'Jal 2 stone earring',
    'Jewellery Designing charges',
    'Juda stick',
    'Kundan st cuff',
    'Lab Chain',
    'Lab cuff',
    'Laef hasli',
    'Laef Stud',
    'Leaf Long Hasli',
    'Leaf Stone earring',
    'Link Rs set',
    'Lond RS chain',
    'Lond tassel earring',
    'Long chain',
    'Long earring',
    'Long earring St',
    'Long hasli',
    'Long RS Chain',
    'Long Rs hasli set',
    'Long st Amethyst earring',
    'Long tie set',
    'Mesh stone earring',
    'Moon chain',
    'Moon earring',
    'Moonstone bracelet',
    'Mop hasli',
    'Mop set',
    'MS Chain',
    'MS n Lab drops',
    'Ms stud',
    'Multi gemstone chain',
    'Multi pearl stone set',
    'Multi square set',
    'Neck Set',
    'Neckchain',
    'Necklace',
    'Necklace bracelet earring set',
    'Necklace Set',
    'Necklace(without earrings)',
    'Needle earring',
    'Oval Charm set',
    'Oval Earring',
    'Oval R.S. Set',
    'Oval Rs chandbali',
    'Oval Rs set',
    'Pearl bar ring',
    'Pearl black hoops',
    'Pearl chain',
    'Pearl circle earing',
    'Pearl drop earring',
    'Pearl drops earing',
    'Pearl Druzi Earing',
    'Pearl Earing',
    'Pearl earring',
    'Pearl flower earing',
    'Pearl hasli',
    'Pearl hook',
    'Pearl hook earring',
    'Pearl Hoops earing',
    'Pearl jalebi stud',
    'Pearl petal earring',
    'Pearl ring',
    'Pearl RS ring',
    'Pearl Rs set',
    'Pearl set',
    'Pearl st earring',
    'Pearl stone earring',
    'Pearl stone lab earring',
    'Pearl stone set',
    'Pearl stud',
    'Pearl Studs',
    'Pendant',
    'Pendants',
    'Pendent',
    'Petal earing',
    'Petal earring',
    'Petal Pearl earring',
    'Pink hook earring',
    'Pink ring',
    'Pirohi earring',
    'Pirohi Rs earring',
    'Plain cuff',
    'Plain Hasli',
    'Polki Cuff',
    'Prome amazonite set',
    'Prome earring hook',
    'Prome loose bracelet',
    'Prome necklace',
    'Pyrite bracelet',
    'Pyrite Pendant',
    'Pyrite Pendent',
    'R.S. chain',
    'R.S. Choker set',
    'R.S. Drop Earring',
    'R.S. Earing',
    'R.S. Half Circle earing',
    'R.S. Hoops earings',
    'R.S. Set',
    'Ra bangle round',
    'rang earring',
    'Rectangle earring',
    'Ring',
    'Rings',
    'Round Earring',
    'Round Rs bangle',
    'Round Rs chandbali',
    'Round stud',
    'RQ drop earrings',
    'RS and green chalcedony earring',
    'RS bangle',
    'Rs bar ring',
    'RS bracelet',
    'Rs chain set',
    'Rs chandbali',
    'RS charm bracelet',
    'RS Chokar',
    'RS Choker',
    'Rs Cuff',
    'RS drop',
    'RS earring',
    'Rs flower bracelet',
    'RS half bangle',
    'RS hook earring',
    'Rs pearl set',
    'RS pendent set',
    'RS pin earring',
    'Rs Pirohi cuff',
    'Rs promo bracelet',
    'RS Round stud',
    'RS Set',
    'Rs square bangle',
    'RS stone choker',
    'RS stud',
    'Rs wheel earring',
    'Sheal pearl earring',
    'Shell Pearl earring',
    'Single charm bracelet',
    'Single R.S. Earing',
    'Single rs bracelet',
    'Single RS Ring',
    'Single stone earring',
    'Single stone ring',
    'Single stone stud',
    'Sipral hasli set',
    'Sp bracelet 5stone',
    'Spiral bracelet',
    'Spiral brass hasli',
    'Spiral Earing',
    'Spiral earring',
    'Spiral earrings',
    'Spiral hasli',
    'Spiral hasli RS',
    'Spiral Hasli Set',
    'Spiral moonstone earring',
    'Spiral Necklace',
    'Spiral ring',
    'Spiral Rs earring',
    'Spiral RS Ring',
    'Spiral RS stud',
    'Spiral set',
    'Spiral stud',
    'Sqaure Rs earring',
    'Sqaure Rs set',
    'Square earing',
    'Square earring',
    'Square RS set',
    'Square stud',
    'Ss chain',
    'St Abstract earring',
    'St earring',
    'St earring blue',
    'St hoops',
    'St RS long set',
    'St Rs u earring',
    'St set',
    'Statement brass earring',
    'Stem leaf earring',
    'Stone cuff',
    'Stone drop',
    'Stone drop earring',
    'Stone Earing',
    'Stone earring',
    'Stone earrings',
    'Stone hasli',
    'Stone hoops',
    'Stone hoops purple',
    'Stone long fall earrings',
    'Stone pendant',
    'Stone ring',
    'Stone ring bar',
    'Stone stem earring',
    'Stone stud',
    'Stone stud earring',
    'Stud',
    'Stud earring pearl',
    'Studs',
    'Sui dhaga gemstone earring',
    'Sun earring hook',
    'T Lock RS Set',
    'Tassel Brass',
    'Tassel Earring',
    'Tassel sp earring',
    'Topaz earring',
    'Topaz stone earring',
    'Torquise hoops',
    'Trainagle long earring',
    'Triangle chandbali',
    'Tye necklace',
    'U Chain',
    'U Chain RS',
    'URS chain',
    'Water Drop big earing',
    'Wave earring',
    'Wave Rs earring',
    'Wheel earring sq',
    'Wheel pearl earring',
    'Wheel stone stud',
    'Wire RS set',
)

# Rates previously used for each item (from the supplied rate sheet). Shown in the Rate drop-down.
ITEM_RATES = {
    '2 Stone AM Bracelet': '220',
    '2 stone bracelet': '220',
    '2 stone earring': '100, 105, 155, 220',
    '3 stone earring': '180, 280',
    '3 Stone Pearl Ring': '300',
    '3 stone ring': '200',
    '3Stone earring': '180',
    '4 Stone AM Bracelet': '350',
    'Aga Rs set': '550',
    'Agate chain set': '550',
    'Agate necklace': '550',
    'Agate ring': '160, 210, 230',
    'Agate Rs set': '400, 450',
    'Agate set': '550, 570, 850',
    'Akshar stud': '200',
    'AM Bracelet': '330, 380',
    'AM Cuff': '350, 700, 750',
    'AM Pearl bracelet': '330, 350',
    'AM Pearl Cz Bracelet': '330',
    'AM Pearl cz tassel': '500',
    'AM Pearl earring': '700, 750',
    'AM Ring': '300',
    'AM Stud': '300',
    'AM Zcz ring': '300',
    'Amethyst cuff': '370',
    'Amethyst Pearl set': '460',
    'Bangle': '450',
    'Bangle bracelet': '450',
    'Bar RS pendent set': '500',
    'BAR RS Set': '550',
    'Bar stone chain': '320, 350',
    'Big circle earing': '350',
    'Big Stone Earing': '450',
    'Black cz Tassel': '500',
    'Black long earring': '260',
    'Black stud': '240, 300',
    'Bracelet': '150, 180, 200, 210, 220, 236, 250, 262, 270, 280, 300, 310, 350, 394, 400, 410, 450, 500, 564, 571, 600, 650, 700, 1000',
    'Bracelets RS': '250',
    'Brass Bar Bracelet': '130',
    'Brass earring': '150, 160, 190, 550, 1750',
    'Brass flower earring': '210',
    'Brass hammer hook': '100',
    'Brass hasli set': '400',
    'Brass hook big': '150',
    'Brass hoops': '350',
    'Brass laef hasli set': '500',
    'Brass set': '350',
    'Brass stud': '85, 110, 120',
    'Bun': '450',
    'Bunch chain': '160, 318, 350',
    'Chain': '50, 70, 85, 100, 120, 135, 150, 160, 200, 220, 250, 340, 350, 360, 450, 600',
    'Chain RS set': '400',
    'Chain set': '350',
    'Charm': '220',
    'Charm bracelet': '150, 210, 250, 403, 450',
    'Charm chain': '300',
    'Charm chain and earring': '430, 480',
    'Charm rs chain': '280',
    'Charm RS set': '380',
    'Charm stone bangle': '270',
    'Charms': '85',
    'Choker': '450',
    'Choker R.S': '1300',
    'Choker Set': '350',
    'Circle Earing': '150, 240',
    'Circle spiral earing': '150',
    'Citrin half bangle': '320',
    'Citrine ring': '180',
    'Coin hammer stud': '180',
    'Coin pearl hasli': '470',
    'Coin set': '1100',
    'Cow Stud': '80',
    'Cresent pearl earring': '320',
    'Cz pearl earring': '300',
    'CZ pendent set': '650',
    'Cz ring': '250',
    'Cz RS earring': '250',
    'Cz stone earring': '350',
    'Cz stone stud': '300',
    'Cz stud': '240, 300',
    'Delicate cz tassel': '300',
    'Delicate pearl earring': '210',
    'Diamond chandbali': '400',
    'Dolphin set': '480, 500',
    'Double line bracelet': '500',
    'Double Rs bracelet': '500',
    'Dragon RS set': '400, 550',
    'Dragon set': '550',
    'Drop R.S. Earing': '210',
    'Drop Stone earring': '260',
    'Drop stone stud': '260',
    'Drop stud': '105',
    'Druzy pearl earring': '350',
    'Durzy pearl earring': '300',
    'Ear cuff': '80, 90, 100',
    'Ear cuffs': '80',
    'Earcuff': '32, 80, 100, 120, 130',
    'Earcuffs': '25, 80, 120, 125',
    'Earing': '80, 210, 225, 240, 250, 260, 300, 315, 320, 330, 350, 450, 500',
    'Earing pearl': '140',
    'Earings': '120, 150, 160, 180, 200, 210, 220, 240, 300, 350, 400, 650, 1150',
    'Earring': '90, 100, 120, 150, 160, 170, 175, 180, 200, 210, 220, 230, 240, 250, 260, 270, 280, 300, 320, 330, 350, 360, 367, 370, 380, 400, 420, 450, 480, 500, 640, 650',
    'Earring enamel': '180',
    'Earrings': '70, 90, 100, 120, 130, 140, 150, 160, 170, 180, 185, 190, 200, 210, 220, 230, 240, 250, 260, 280, 288, 300, 320, 335, 350, 360, 370, 380, 400, 420, 450, 480, 485, 650, 700, 1100',
    'Earrings Stud': '350',
    'Enamel earring': '400',
    'Enamel hoops': '150, 200',
    'Enamel wave hoops': '130',
    'Evil eye earring': '350',
    'Expo ring': '280, 300, 350, 400, 450, 900',
    'Expo stud pearl MS': '370',
    'Export Cuff': '200, 1300',
    'Flower Earing': '220',
    'Flower RS bangle': '330',
    'Flower RS Stud': '230',
    'Gem stone pendants': '55',
    'Gem stone pendants ss chain': '100',
    'Gem stone stud': '100',
    'Gemstone bracelet': '300',
    'Gen Stone Studs': '100',
    'Green Cuff': '450',
    'Green drop': '450',
    'Green earring': '250',
    'Green flower set': '450',
    'Half bangle cuff': '320',
    'Half Rs bangle': '320, 330',
    'Hammer coin hasli': '550',
    'Hammer hasli': '370',
    'Hammer Stone stud': '230',
    'Hammered coin hasli': '550',
    'Hasli': '180, 200, 250, 310, 356, 370, 380, 400, 420, 425, 440, 450, 520, 550, 600, 650, 950, 1300',
    'Hasli Earring': '320, 345',
    'Hasli pearl set': '450',
    'Hasli RS long': '360, 400',
    'Hasli set': '500, 600',
    'Hasli stone': '600',
    'Hasli(without earrings)': '450',
    'Hathphool': '450',
    'Heart Charm chain': '300',
    'Hexagon earings': '220',
    'Hook rs earring': '160',
    'Hoops': '250',
    'Jal 2 stone earring': '270',
    'Jewellery Designing charges': '63.2, 4719, 5187.4',
    'Juda stick': '220',
    'Kundan st cuff': '700',
    'Lab Chain': '650',
    'Lab cuff': '100, 350, 550',
    'Laef hasli': '250',
    'Laef Stud': '240',
    'Leaf Long Hasli': '250',
    'Leaf Stone earring': '240',
    'Link Rs set': '550',
    'Lond RS chain': '650',
    'Lond tassel earring': '380',
    'Long chain': '650',
    'Long earring': '260, 270',
    'Long earring St': '450',
    'Long hasli': '400',
    'Long RS Chain': '500',
    'Long Rs hasli set': '400, 420',
    'Long st Amethyst earring': '450',
    'Long tie set': '950',
    'Mesh stone earring': '450',
    'Moon chain': '300',
    'Moon earring': '150',
    'Moonstone bracelet': '250',
    'Mop hasli': '240',
    'Mop set': '500',
    'MS Chain': '650',
    'MS n Lab drops': '150',
    'Ms stud': '150',
    'Multi gemstone chain': '400',
    'Multi pearl stone set': '500',
    'Multi square set': '500',
    'Neck Set': '1550',
    'Neckchain': '580, 600',
    'Necklace': '100, 150, 200, 240, 250, 270, 340, 350, 400, 450, 470, 480, 500, 550, 600, 650, 700, 750, 845, 850, 900, 950, 1050',
    'Necklace bracelet earring set': '1250',
    'Necklace Set': '490, 680, 950',
    'Necklace(without earrings)': '450',
    'Needle earring': '170',
    'Oval Charm set': '380',
    'Oval Earring': '320',
    'Oval R.S. Set': '350',
    'Oval Rs chandbali': '370',
    'Oval Rs set': '150, 400, 450',
    'Pearl bar ring': '170, 220',
    'Pearl black hoops': '450',
    'Pearl chain': '160, 200, 350',
    'Pearl circle earing': '240, 320',
    'Pearl drop earring': '150',
    'Pearl drops earing': '140',
    'Pearl Druzi Earing': '350',
    'Pearl Earing': '240',
    'Pearl earring': '240, 250, 300, 350, 600, 650',
    'Pearl flower earing': '80, 322',
    'Pearl hasli': '370, 420',
    'Pearl hook': '200',
    'Pearl hook earring': '250, 300',
    'Pearl Hoops earing': '240',
    'Pearl jalebi stud': '230',
    'Pearl petal earring': '300',
    'Pearl ring': '200, 240, 300',
    'Pearl RS ring': '220',
    'Pearl Rs set': '500',
    'Pearl set': '700',
    'Pearl st earring': '600',
    'Pearl stone earring': '240',
    'Pearl stone lab earring': '300',
    'Pearl stone set': '750',
    'Pearl stud': '120, 240, 300',
    'Pearl Studs': '240',
    'Pendant': '55, 75, 85, 110, 490, 500, 506, 508',
    'Pendants': '80, 85',
    'Pendent': '55',
    'Petal earing': '220',
    'Petal earring': '240, 260, 350',
    'Petal Pearl earring': '350',
    'Pink hook earring': '250',
    'Pink ring': '150',
    'Pirohi earring': '250',
    'Pirohi Rs earring': '240',
    'Plain cuff': '120',
    'Plain Hasli': '250',
    'Polki Cuff': '700',
    'Prome amazonite set': '550',
    'Prome earring hook': '160',
    'Prome loose bracelet': '400',
    'Prome necklace': '500',
    'Pyrite bracelet': '370',
    'Pyrite Pendant': '109, 110, 180',
    'Pyrite Pendent': '110',
    'R.S. chain': '150',
    'R.S. Choker set': '750, 900',
    'R.S. Drop Earring': '160',
    'R.S. Earing': '240',
    'R.S. Half Circle earing': '210',
    'R.S. Hoops earings': '160, 350',
    'R.S. Set': '450, 480',
    'Ra bangle round': '450',
    'rang earring': '200',
    'Rectangle earring': '240',
    'Ring': '70, 100, 115, 120, 130, 140, 150, 160, 180, 189, 200, 209, 210, 220, 240, 250, 265, 300, 328, 350, 400, 430, 500, 528, 700, 900',
    'Rings': '110, 130',
    'Round Earring': '400',
    'Round Rs bangle': '450',
    'Round Rs chandbali': '375',
    'Round stud': '90',
    'RQ drop earrings': '300',
    'RS and green chalcedony earring': '650',
    'RS bangle': '450',
    'Rs bar ring': '160',
    'RS bracelet': '250',
    'Rs chain set': '480',
    'Rs chandbali': '370',
    'RS charm bracelet': '150',
    'RS Chokar': '450',
    'RS Choker': '350, 450',
    'Rs Cuff': '500, 550',
    'RS drop': '160',
    'RS earring': '230, 240',
    'Rs flower bracelet': '330',
    'RS half bangle': '320, 330',
    'RS hook earring': '160',
    'Rs pearl set': '950',
    'RS pendent set': '220',
    'RS pin earring': '210',
    'Rs Pirohi cuff': '450',
    'Rs promo bracelet': '400',
    'RS Round stud': '400',
    'RS Set': '215, 250, 450, 480, 500',
    'Rs square bangle': '450',
    'RS stone choker': '450',
    'RS stud': '130',
    'Rs wheel earring': '450',
    'Sheal pearl earring': '300, 320, 700',
    'Shell Pearl earring': '300',
    'Single charm bracelet': '150',
    'Single R.S. Earing': '180',
    'Single rs bracelet': '250',
    'Single RS Ring': '130, 260, 270',
    'Single stone earring': '160',
    'Single stone ring': '130',
    'Single stone stud': '120',
    'Sipral hasli set': '240, 400, 480',
    'Sp bracelet 5stone': '300',
    'Spiral bracelet': '220',
    'Spiral brass hasli': '400',
    'Spiral Earing': '150',
    'Spiral earring': '160, 220',
    'Spiral earrings': '200',
    'Spiral hasli': '400',
    'Spiral hasli RS': '240, 400',
    'Spiral Hasli Set': '440',
    'Spiral moonstone earring': '160',
    'Spiral Necklace': '350',
    'Spiral ring': '205, 210',
    'Spiral Rs earring': '160',
    'Spiral RS Ring': '160',
    'Spiral RS stud': '220',
    'Spiral set': '1000',
    'Spiral stud': '200, 220',
    'Sqaure Rs earring': '240',
    'Sqaure Rs set': '500',
    'Square earing': '220',
    'Square earring': '210',
    'Square RS set': '500',
    'Square stud': '140',
    'Ss chain': '100, 130',
    'St Abstract earring': '240',
    'St earring': '300',
    'St earring blue': '500',
    'St hoops': '400',
    'St RS long set': '750',
    'St Rs u earring': '420',
    'St set': '1100',
    'Statement brass earring': '350',
    'Stem leaf earring': '200',
    'Stone cuff': '420, 550',
    'Stone drop': '240',
    'Stone drop earring': '220',
    'Stone Earing': '210, 240, 700',
    'Stone earring': '160, 220, 230, 240, 260',
    'Stone earrings': '160, 220, 240',
    'Stone hasli': '400',
    'Stone hoops': '450',
    'Stone hoops purple': '400',
    'Stone long fall earrings': '600',
    'Stone pendant': '85',
    'Stone ring': '120, 300',
    'Stone ring bar': '160',
    'Stone stem earring': '240',
    'Stone stud': '120, 150, 230',
    'Stone stud earring': '400',
    'Stud': '120, 130, 170, 210',
    'Stud earring pearl': '450',
    'Studs': '120, 125, 130, 150, 170, 210, 300',
    'Sui dhaga gemstone earring': '180',
    'Sun earring hook': '230',
    'T Lock RS Set': '240, 400',
    'Tassel Brass': '400',
    'Tassel Earring': '380, 480',
    'Tassel sp earring': '230',
    'Topaz earring': '380',
    'Topaz stone earring': '400',
    'Torquise hoops': '450',
    'Trainagle long earring': '240',
    'Triangle chandbali': '450',
    'Tye necklace': '950',
    'U Chain': '150',
    'U Chain RS': '150',
    'URS chain': '150',
    'Water Drop big earing': '350',
    'Wave earring': '240',
    'Wave Rs earring': '200, 210',
    'Wheel earring sq': '450',
    'Wheel pearl earring': '140',
    'Wheel stone stud': '400',
    'Wire RS set': '1550',
}


# ==========================================================================
#  SECTION 1 - PATHS / FOLDER HANDLING  (works for .py, PyInstaller .exe, Inno Setup install)
# ==========================================================================

def _app_base_dir():
    """Folder of the .py file, or of the .exe when frozen (PyInstaller)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _is_writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".sbm_write_test_%d" % os.getpid())
        with open(probe, "w") as fh:
            fh.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


class AppPaths:
    """Resolves and creates /database, /invoices_pdf, /backup."""

    def __init__(self, root=None):
        self.root = root or self._resolve_root()
        self.db_dir = os.path.join(self.root, "database")
        self.pdf_dir = os.path.join(self.root, "invoices_pdf")
        self.backup_dir = os.path.join(self.root, "backup")
        self.export_dir = os.path.join(self.root, "exports")      # e-invoice / e-way bill JSON, CSV reports
        self.db_path = os.path.join(self.db_dir, DB_FILENAME)
        self.users_db_path = os.path.join(self.db_dir, USERS_DB_FILENAME)
        self.log_path = os.path.join(self.root, "error.log")
        self.ensure()

    @staticmethod
    def _resolve_root():
        override = os.environ.get("SBM_DATA_DIR")
        if override and _is_writable_dir(override):
            return os.path.abspath(override)
        base = _app_base_dir()
        if _is_writable_dir(base):
            return base
        if sys.platform.startswith("win"):
            fallback = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                                    "JewelleryInvoiceMaker")
        else:
            fallback = os.path.join(os.path.expanduser("~"), ".jewellery_invoice_maker")
        os.makedirs(fallback, exist_ok=True)
        return fallback

    def ensure(self):
        for d in (self.db_dir, self.pdf_dir, self.backup_dir, self.export_dir):
            os.makedirs(d, exist_ok=True)


def log_error(paths, text):
    try:
        with open(paths.log_path, "a", encoding="utf-8") as fh:
            fh.write("[%s]\n%s\n\n" % (datetime.now().isoformat(timespec="seconds"), text))
    except OSError:
        pass


# ==========================================================================
#  SECTION 2 - SHARED HELPERS (money, formatting, validation, words)
# ==========================================================================

CENT = Decimal("0.01")
GST_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def D(value, default=Decimal("0")):
    """Lenient Decimal conversion."""
    try:
        if value is None:
            return default
        s = str(value).replace(",", "").strip()
        if s == "":
            return default
        d = Decimal(s)
        return d if d.is_finite() else default
    except (InvalidOperation, ValueError):
        return default


def is_number(value):
    try:
        s = str(value).replace(",", "").strip()
        return s != "" and Decimal(s).is_finite()
    except (InvalidOperation, ValueError):
        return False


def q2(x):
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_money(value):
    """Indian digit grouping, 2 decimals:  1234567.5 -> 12,34,567.50"""
    v = q2(D(value))
    neg = v < 0
    ip, fp = ("%.2f" % abs(v)).split(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        ip = ",".join(groups + [tail])
    return ("-" if neg else "") + ip + "." + fp


def fmt_num(value, places=3):
    """Number without trailing zeros (qty / percent)."""
    d = D(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _below_1000(n):
    out = []
    if n >= 100:
        out.append(_ONES[n // 100] + " Hundred")
        n %= 100
    if n >= 20:
        out.append(_TENS[n // 10] + ((" " + _ONES[n % 10]) if n % 10 else ""))
    elif n > 0:
        out.append(_ONES[n])
    return " ".join(out)


def _int_words(n):
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10 ** 7)
    lakh, n = divmod(n, 10 ** 5)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append(_int_words(crore) + " Crore")
    if lakh:
        parts.append(_below_1000(lakh) + " Lakh")
    if thousand:
        parts.append(_below_1000(thousand) + " Thousand")
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def amount_in_words(amount):
    amount = q2(D(amount))
    rupees = int(amount)
    paise = int((amount - rupees) * 100)
    text = "Rupees " + _int_words(rupees)
    if paise:
        text += " and " + _int_words(paise) + " Paise"
    return text + " Only"


def financial_year(d):
    y = d.year
    return "%d-%02d" % ((y, (y + 1) % 100) if d.month >= 4 else (y - 1, y % 100))


def iso_to_display(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (ValueError, TypeError):
        return iso or ""


def safe_filename(text):
    return re.sub(r"[^A-Za-z0-9._ -]+", "-", text).strip(" .-") or "invoice"


def parse_rate_list(text):
    """'220, 100 ,105' -> ('100, 105, 220', ['100','105','220']). Raises ValueError on bad tokens."""
    vals = set()
    for tok in re.split(r"[,;\s]+", str(text or "").strip()):
        if not tok:
            continue
        if not is_number(tok) or D(tok) < 0:
            raise ValueError(tok)
        vals.add(q2(D(tok)))
    ordered = sorted(vals)
    labels = [fmt_num(v, 2) for v in ordered]
    return ", ".join(labels), labels


INDIAN_STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
    "97": "Other Territory", "96": "Other Country",
}
PIN_RE = re.compile(r"^[1-9]\d{5}$")
HSN_RE = re.compile(r"^\d{4,8}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DOC_NO_RE = re.compile(r"^[A-Z1-9][A-Z0-9/-]{0,15}$")


def state_label(code):
    return "%s - %s" % (code, INDIAN_STATES[code]) if code in INDIAN_STATES else ""


def state_from_gstin(gstin):
    g = (gstin or "").strip().upper()
    return g[:2] if GST_RE.match(g) and g[:2] in INDIAN_STATES else ""


def mobile_digits(mobile, country="91"):
    """Digits only, with the country code added when a plain 10-digit number is given."""
    d = re.sub(r"\D", "", mobile or "")
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return (country + d) if len(d) == 10 else d


class ValidationError(Exception):
    def __init__(self, messages):
        self.messages = list(messages)
        super().__init__("\n".join(self.messages))


class BackupError(Exception):
    pass


# ==========================================================================
#  SECTION 3 - DATABASE LAYER (SQLite). SQL lives only here.
# ==========================================================================

REQUIRED_TABLES = ("customers", "invoices", "invoice_items", "tax_summary")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    default_rate REAL,
    default_gst  REAL,
    rate_list    TEXT
);
CREATE TABLE IF NOT EXISTS customers (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    mobile  TEXT NOT NULL DEFAULT '',
    gst_no  TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS invoices (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no   TEXT NOT NULL UNIQUE,
    invoice_date TEXT NOT NULL,
    customer_id  INTEGER NOT NULL REFERENCES customers(id),
    is_igst      INTEGER NOT NULL DEFAULT 0,
    subtotal     REAL NOT NULL DEFAULT 0,
    total_gst    REAL NOT NULL DEFAULT 0,
    round_off    REAL NOT NULL DEFAULT 0,
    grand_total  REAL NOT NULL DEFAULT 0,
    shipping_amount REAL NOT NULL DEFAULT 0,
    shipping_gst    REAL NOT NULL DEFAULT 0,
    created_at   TEXT,
    updated_at   TEXT
);
CREATE TABLE IF NOT EXISTS invoice_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    line_no     INTEGER NOT NULL,
    item_name   TEXT NOT NULL,
    qty         REAL NOT NULL,
    rate        REAL NOT NULL,
    gst_percent REAL NOT NULL DEFAULT 0,
    amount      REAL NOT NULL,
    gst_amount  REAL NOT NULL,
    total       REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tax_summary (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id    INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    gst_percent   REAL NOT NULL,
    taxable_value REAL NOT NULL,
    cgst          REAL NOT NULL DEFAULT 0,
    sgst          REAL NOT NULL DEFAULT 0,
    igst          REAL NOT NULL DEFAULT 0,
    total_tax     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_master (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    address    TEXT NOT NULL DEFAULT '',
    city       TEXT NOT NULL DEFAULT '',
    state_code TEXT NOT NULL DEFAULT '',
    pincode    TEXT NOT NULL DEFAULT '',
    mobile     TEXT NOT NULL DEFAULT '',
    email      TEXT NOT NULL DEFAULT '',
    gst_no     TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    pay_date   TEXT NOT NULL,
    amount     REAL NOT NULL,
    mode       TEXT NOT NULL DEFAULT 'Cash',
    reference  TEXT NOT NULL DEFAULT '',
    notes      TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS einvoice (
    invoice_id INTEGER PRIMARY KEY REFERENCES invoices(id) ON DELETE CASCADE,
    irn        TEXT NOT NULL DEFAULT '',
    ack_no     TEXT NOT NULL DEFAULT '',
    ack_date   TEXT NOT NULL DEFAULT '',
    signed_qr  TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS eway (
    invoice_id       INTEGER PRIMARY KEY REFERENCES invoices(id) ON DELETE CASCADE,
    ewb_no           TEXT NOT NULL DEFAULT '',
    ewb_date         TEXT NOT NULL DEFAULT '',
    valid_upto       TEXT NOT NULL DEFAULT '',
    trans_mode       TEXT NOT NULL DEFAULT '1',
    distance         INTEGER NOT NULL DEFAULT 0,
    vehicle_no       TEXT NOT NULL DEFAULT '',
    vehicle_type     TEXT NOT NULL DEFAULT 'R',
    transporter_name TEXT NOT NULL DEFAULT '',
    transporter_id   TEXT NOT NULL DEFAULT '',
    trans_doc_no     TEXT NOT NULL DEFAULT '',
    trans_doc_date   TEXT NOT NULL DEFAULT '',
    updated_at       TEXT
);
CREATE INDEX IF NOT EXISTS ix_payments_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS ix_master_name ON customer_master(name);
CREATE INDEX IF NOT EXISTS ix_invoices_date   ON invoices(invoice_date);
CREATE INDEX IF NOT EXISTS ix_items_invoice   ON invoice_items(invoice_id);
CREATE INDEX IF NOT EXISTS ix_tax_invoice     ON tax_summary(invoice_id);
CREATE INDEX IF NOT EXISTS ix_customers_name  ON customers(name);
"""


def _like(text):
    """Escape a user string for LIKE ... ESCAPE '\\'."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class Database:
    """Thin SQLite repository. No business rules here."""

    def __init__(self, path):
        self.path = path
        self.conn = None
        self.recovered_corrupt_file = None   # set if a damaged DB was set aside at startup
        self._open_with_recovery()

    # ---- connection / schema -------------------------------------------
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=15, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _open_with_recovery(self):
        try:
            self.conn = self._connect()
            if self.conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity check failed")
            self.ensure_schema()
        except sqlite3.DatabaseError:
            # Corrupt / not a database: keep the bad file for the user, start a fresh DB.
            try:
                if self.conn:
                    self.conn.close()
            except sqlite3.Error:
                pass
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            bad = self.path + ".corrupt_" + stamp
            os.replace(self.path, bad)
            self.recovered_corrupt_file = bad
            self.conn = self._connect()
            self.ensure_schema()

    def _add_column_if_missing(self, table, column, decl):
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(%s)" % table)]
        if column not in cols:
            self.conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, decl))

    def ensure_schema(self):
        self.conn.executescript(SCHEMA_SQL)
        # upgrade databases / backups created by earlier versions
        self._add_column_if_missing("items", "rate_list", "TEXT")
        self._add_column_if_missing("invoices", "shipping_amount", "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("invoices", "shipping_gst", "REAL NOT NULL DEFAULT 0")
        # --- version 2: item code / HSN, discounts, place of supply, customer contact + state
        self._add_column_if_missing("items", "code", "TEXT")
        self._add_column_if_missing("items", "hsn", "TEXT")
        self._add_column_if_missing("invoices", "place_of_supply", "TEXT NOT NULL DEFAULT ''")
        self._add_column_if_missing("invoices", "discount_total", "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("invoices", "notes", "TEXT NOT NULL DEFAULT ''")
        self._add_column_if_missing("invoice_items", "item_code", "TEXT")
        self._add_column_if_missing("invoice_items", "hsn", "TEXT")
        self._add_column_if_missing("invoice_items", "discount_percent", "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("invoice_items", "discount_amount", "REAL NOT NULL DEFAULT 0")
        self._add_column_if_missing("invoice_items", "taxable_value", "REAL")
        for col in ("email", "city", "state_code", "pincode"):
            self._add_column_if_missing("customers", col, "TEXT NOT NULL DEFAULT ''")
        self._add_column_if_missing("customers", "master_id", "INTEGER")
        self._add_column_if_missing("tax_summary", "hsn", "TEXT NOT NULL DEFAULT ''")
        self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_items_code ON items(code)")
        self.conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
        # seed the item master exactly once (so a deliberately emptied list stays empty)
        seeded = self.setting_get("items_seeded")
        if seeded != "1":
            if self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
                self.conn.executemany("INSERT OR IGNORE INTO items(name) VALUES (?)",
                                      [(n,) for n in ITEM_MASTER])
            self.setting_set("items_seeded", "1")
        # one-time load of the supplied rate list (only fills items that have no rates yet)
        if self.setting_get("rates_seeded") != "1":
            for name, rl in ITEM_RATES.items():
                single = float(rl) if rl and "," not in rl else None
                self.conn.execute(
                    "UPDATE items SET rate_list=?, default_rate=COALESCE(default_rate, ?) "
                    "WHERE name=? AND rate_list IS NULL", (rl, single, name))
            self.setting_set("rates_seeded", "1")
        self._assign_missing_codes()
        if self.setting_get("master_seeded") != "1":
            # upgrade from version 1: build the saved-customer list from the customers on existing invoices
            for r in self.conn.execute(
                    "SELECT c.name, c.address, c.mobile, c.gst_no FROM customers c WHERE c.id IN "
                    "(SELECT MAX(c2.id) FROM customers c2 GROUP BY lower(c2.name), c2.gst_no) ORDER BY c.name"
                    ).fetchall():
                self.conn.execute(
                    "INSERT INTO customer_master(name,address,mobile,gst_no,created_at) "
                    "SELECT ?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM customer_master "
                    "WHERE lower(name)=lower(?) AND gst_no=?)",
                    (r[0], r[1], r[2], r[3], datetime.now().isoformat(timespec="seconds"), r[0], r[3]))
            self.setting_set("master_seeded", "1")
        self.conn.execute(
            "UPDATE customers SET master_id=(SELECT m.id FROM customer_master m WHERE m.name=customers.name "
            "COLLATE NOCASE AND m.gst_no=customers.gst_no ORDER BY (m.mobile=customers.mobile) DESC, m.id LIMIT 1) "
            "WHERE master_id IS NULL")
        self.conn.commit()

    def _assign_missing_codes(self):
        """Give every item without a code the next free code (IT0001, IT0002, ...)."""
        rows = self.conn.execute("SELECT id FROM items WHERE code IS NULL OR code='' ORDER BY id").fetchall()
        if not rows:
            return
        prefix = (self.setting_get("item_code_prefix") or "IT").strip() or "IT"
        top = 0
        for (c,) in self.conn.execute("SELECT code FROM items WHERE code IS NOT NULL AND code<>''"):
            m = re.search(r"(\d+)$", c)
            if m:
                top = max(top, int(m.group(1)))
        for (iid,) in rows:
            top += 1
            self.conn.execute("UPDATE items SET code=? WHERE id=?", ("%s%04d" % (prefix, top), iid))

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    # ---- settings ---------------------------------------------------------
    def setting_get(self, key, default=None):
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def setting_set(self, key, value):
        self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def settings_all(self):
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT key,value FROM settings")}

    def settings_set_many(self, mapping):
        with self.conn:
            for k, v in mapping.items():
                self.setting_set(k, v)

    # ---- item master --------------------------------------------------------
    def items_list(self):
        return [dict(r) for r in self.conn.execute(
            "SELECT code, name, hsn, default_rate, default_gst, rate_list FROM items ORDER BY name COLLATE NOCASE")]

    def item_names(self):
        return [r[0] for r in self.conn.execute(
            "SELECT name FROM items ORDER BY name COLLATE NOCASE")]

    def item_get(self, name):
        r = self.conn.execute("SELECT code, name, hsn, default_rate, default_gst, rate_list FROM items WHERE name=?",
                              (name,)).fetchone()
        return dict(r) if r else None

    def items_add_names(self, names):
        """Insert names that do not exist yet; returns number added."""
        before = self.conn.total_changes
        with self.conn:
            self.conn.executemany("INSERT OR IGNORE INTO items(name) VALUES(?)", [(n,) for n in names])
            self._assign_missing_codes()
        return self.conn.total_changes - before - 0

    def item_by_code(self, code):
        r = self.conn.execute("SELECT code, name, hsn, default_rate, default_gst, rate_list FROM items "
                              "WHERE code=? COLLATE NOCASE", (code,)).fetchone()
        return dict(r) if r else None

    def items_replace_all(self, rows):
        """rows: iterable of (name, default_rate, default_gst, rate_list, code, hsn). Blank code -> auto."""
        with self.conn:
            self.conn.execute("DELETE FROM items")
            self.conn.executemany(
                "INSERT OR IGNORE INTO items(name, default_rate, default_gst, rate_list, code, hsn) "
                "VALUES(?,?,?,?,?,?)", rows)
            self._assign_missing_codes()

    def items_upsert_rates(self, pairs):
        """pairs: (name, rate_list). Adds unknown items, updates the rate list of existing ones.
        Returns (added, updated)."""
        added = updated = 0
        with self.conn:
            for name, rl in pairs:
                r = self.conn.execute("SELECT id, rate_list FROM items WHERE name=?", (name,)).fetchone()
                if r is None:
                    self.conn.execute("INSERT INTO items(name, rate_list) VALUES(?,?)", (name, rl or None))
                    self._assign_missing_codes()
                    added += 1
                elif rl and rl != r["rate_list"]:
                    self.conn.execute("UPDATE items SET rate_list=? WHERE id=?", (rl, r["id"]))
                    updated += 1
        return added, updated

    # ---- customers ----------------------------------------------------------
    def customer_names(self):
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT name FROM customer_master ORDER BY name COLLATE NOCASE")]

    def customer_latest(self, name):
        r = self.conn.execute(
            "SELECT name,address,mobile,gst_no FROM customers WHERE name=? COLLATE NOCASE "
            "ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        return dict(r) if r else None

    def _customer_id(self, c):
        key = (c["name"], c["address"], c["mobile"], c["gst"], c.get("email", ""), c.get("city", ""),
               c.get("state_code", ""), c.get("pincode", ""))
        r = self.conn.execute(
            "SELECT id FROM customers WHERE name=? AND address=? AND mobile=? AND gst_no=? AND email=? "
            "AND city=? AND state_code=? AND pincode=?", key).fetchone()
        if r:
            return r[0]
        cur = self.conn.execute(
            "INSERT INTO customers(name,address,mobile,gst_no,email,city,state_code,pincode) "
            "VALUES(?,?,?,?,?,?,?,?)", key)
        return cur.lastrowid

    # ---- customer master (the saved customer list) -----------------------------
    def master_upsert(self, c):
        """Create or refresh the saved customer matching (name, GSTIN). Returns its id."""
        r = self.conn.execute(
            "SELECT id FROM customer_master WHERE name=? COLLATE NOCASE AND gst_no=? AND mobile=?",
            (c["name"], c["gst"], c["mobile"])).fetchone()
        vals = (c["address"], c.get("city", ""), c.get("state_code", ""), c.get("pincode", ""), c["mobile"],
                c.get("email", ""))
        if r:
            self.conn.execute("UPDATE customer_master SET address=?,city=?,state_code=?,pincode=?,mobile=?,"
                              "email=? WHERE id=?", vals + (r[0],))
            return r[0]
        cur = self.conn.execute(
            "INSERT INTO customer_master(address,city,state_code,pincode,mobile,email,name,gst_no,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)", vals + (c["name"], c["gst"], datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid

    def master_save(self, rec, master_id=None):
        with self.conn:
            if master_id is None:
                cur = self.conn.execute(
                    "INSERT INTO customer_master(address,city,state_code,pincode,mobile,email,name,gst_no,created_at)"
                    " VALUES(?,?,?,?,?,?,?,?,?)",
                    (rec["address"], rec.get("city", ""), rec.get("state_code", ""), rec.get("pincode", ""),
                     rec["mobile"], rec.get("email", ""), rec["name"], rec["gst"],
                     datetime.now().isoformat(timespec="seconds")))
                return cur.lastrowid
            self.conn.execute(
                "UPDATE customer_master SET name=?,address=?,city=?,state_code=?,pincode=?,mobile=?,email=?,"
                "gst_no=? WHERE id=?", (rec["name"], rec["address"], rec.get("city", ""), rec.get("state_code", ""),
                                         rec.get("pincode", ""), rec["mobile"], rec.get("email", ""), rec["gst"],
                                         master_id))
            return master_id

    def master_exists(self, name, gst, mobile, exclude_id=None):
        r = self.conn.execute(
            "SELECT id FROM customer_master WHERE name=? COLLATE NOCASE AND gst_no=? AND mobile=?",
            (name, gst, mobile)).fetchone()
        return bool(r) and r[0] != exclude_id

    def master_delete(self, master_id):
        with self.conn:
            return self.conn.execute("DELETE FROM customer_master WHERE id=?", (master_id,)).rowcount > 0

    def master_get(self, master_id):
        r = self.conn.execute("SELECT * FROM customer_master WHERE id=?", (master_id,)).fetchone()
        return dict(r) if r else None

    def master_list(self, text=""):
        sql = ("SELECT m.*, COALESCE(b.billed,0) AS billed, COALESCE(b.paid,0) AS paid FROM customer_master m "
               "LEFT JOIN (SELECT c.master_id AS mid, SUM(i.grand_total) AS billed, "
               "SUM((SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.invoice_id=i.id)) AS paid "
               "FROM invoices i JOIN customers c ON c.id=i.customer_id GROUP BY c.master_id) b "
               "ON b.mid=m.id WHERE 1=1")
        args = []
        if (text or "").strip():
            like = _like(text.strip())
            sql += (" AND (m.name LIKE ? ESCAPE '\\' OR m.mobile LIKE ? ESCAPE '\\' OR m.gst_no LIKE ? ESCAPE '\\'"
                    " OR m.city LIKE ? ESCAPE '\\')")
            args = [like] * 4
        sql += " ORDER BY m.name COLLATE NOCASE"
        return [dict(r) for r in self.conn.execute(sql, args)]

    def master_latest(self, name):
        r = self.conn.execute("SELECT * FROM customer_master WHERE name=? COLLATE NOCASE ORDER BY id DESC LIMIT 1",
                              (name,)).fetchone()
        return dict(r) if r else None

    def _purge_orphan_customers(self):
        self.conn.execute("DELETE FROM customers WHERE id NOT IN (SELECT customer_id FROM invoices)")

    # ---- invoices ------------------------------------------------------------
    def invoice_numbers_like(self, prefix):
        return [r[0] for r in self.conn.execute(
            "SELECT invoice_no FROM invoices WHERE invoice_no LIKE ? ESCAPE '\\'",
            (_like(prefix)[1:],))]

    def invoice_no_exists(self, invoice_no, exclude_id=None):
        r = self.conn.execute("SELECT id FROM invoices WHERE invoice_no=?", (invoice_no,)).fetchone()
        return bool(r) and r[0] != exclude_id

    def invoice_save(self, invoice_id, header, customer, lines, tax_rows):
        """Insert (invoice_id None) or fully update an invoice in ONE transaction."""
        now = datetime.now().isoformat(timespec="seconds")
        with self.conn:
            cust_id = self._customer_id(customer)
            vals = (header["invoice_date"], cust_id, int(header["is_igst"]), header["subtotal"],
                    header["total_gst"], header["round_off"], header["grand_total"],
                    header["shipping_amount"], header["shipping_gst"], header.get("place_of_supply", ""),
                    header.get("discount_total", 0), header.get("notes", ""))
            if invoice_id is None:
                cur = self.conn.execute(
                    "INSERT INTO invoices(invoice_no,invoice_date,customer_id,is_igst,subtotal,"
                    "total_gst,round_off,grand_total,shipping_amount,shipping_gst,place_of_supply,discount_total,notes,"
                    "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (header["invoice_no"],) + vals + (now, now))
                invoice_id = cur.lastrowid
            else:
                n = self.conn.execute(
                    "UPDATE invoices SET invoice_date=?,customer_id=?,is_igst=?,subtotal=?,total_gst=?,"
                    "round_off=?,grand_total=?,shipping_amount=?,shipping_gst=?,place_of_supply=?,discount_total=?,"
                    "notes=?,updated_at=? WHERE id=?", vals + (now, invoice_id)).rowcount
                if n == 0:
                    raise sqlite3.DatabaseError("Invoice no longer exists.")
                self.conn.execute("DELETE FROM invoice_items WHERE invoice_id=?", (invoice_id,))
                self.conn.execute("DELETE FROM tax_summary WHERE invoice_id=?", (invoice_id,))
            self.conn.executemany(
                "INSERT INTO invoice_items(invoice_id,line_no,item_name,qty,rate,gst_percent,amount,"
                "gst_amount,total,item_code,hsn,discount_percent,discount_amount,taxable_value) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [(invoice_id, i + 1, l["name"], l["qty"], l["rate"], l["gst"], l["amount"],
                  l["gst_amount"], l["total"], l.get("code", ""), l.get("hsn", ""), l.get("disc_pct", 0),
                  l.get("disc_amt", 0), l.get("taxable", l["amount"])) for i, l in enumerate(lines)])
            self.conn.executemany(
                "INSERT INTO tax_summary(invoice_id,gst_percent,taxable_value,cgst,sgst,igst,total_tax,hsn)"
                " VALUES(?,?,?,?,?,?,?,?)",
                [(invoice_id, t["gst"], t["taxable"], t["cgst"], t["sgst"], t["igst"], t["tax"], t.get("hsn", ""))
                 for t in tax_rows])
            mid = self.master_upsert(customer)
            self.conn.execute("UPDATE customers SET master_id=? WHERE id=(SELECT customer_id FROM invoices "
                              "WHERE id=?)", (mid, invoice_id))
            self._purge_orphan_customers()
        return invoice_id

    def invoice_get(self, invoice_id):
        h = self.conn.execute(
            "SELECT i.*, c.name AS c_name, c.address AS c_address, c.mobile AS c_mobile, c.gst_no AS c_gst, "
            "c.email AS c_email, c.city AS c_city, c.state_code AS c_state, c.pincode AS c_pincode "
            "FROM invoices i JOIN customers c ON c.id=i.customer_id WHERE i.id=?", (invoice_id,)).fetchone()
        if not h:
            return None
        lines = [dict(r) for r in self.conn.execute(
            "SELECT * FROM invoice_items WHERE invoice_id=? ORDER BY line_no", (invoice_id,))]
        taxes = [dict(r) for r in self.conn.execute(
            "SELECT * FROM tax_summary WHERE invoice_id=? ORDER BY hsn, gst_percent", (invoice_id,))]
        return {"header": dict(h), "lines": lines, "tax_rows": taxes}

    def invoice_delete(self, invoice_id):
        with self.conn:
            n = self.conn.execute("DELETE FROM invoices WHERE id=?", (invoice_id,)).rowcount
            self._purge_orphan_customers()
        return n > 0

    def invoice_search(self, text="", date_from=None, date_to=None, limit=500):
        sql = ("SELECT i.id, i.invoice_no, i.invoice_date, c.name AS customer, c.mobile, i.grand_total, "
               "COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.invoice_id=i.id),0) AS paid, "
               "(SELECT 1 FROM einvoice e WHERE e.invoice_id=i.id AND e.irn<>'') AS has_irn, "
               "(SELECT 1 FROM eway w WHERE w.invoice_id=i.id AND w.ewb_no<>'') AS has_ewb "
               "FROM invoices i JOIN customers c ON c.id=i.customer_id WHERE 1=1")
        args = []
        text = (text or "").strip()
        if text:
            like = _like(text)
            sql += (" AND (i.invoice_no LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\' OR c.mobile LIKE ? "
                    "ESCAPE '\\' OR EXISTS (SELECT 1 FROM invoice_items it WHERE it.invoice_id=i.id "
                    "AND it.item_name LIKE ? ESCAPE '\\'))")
            args += [like, like, like, like]
        if date_from:
            sql += " AND i.invoice_date >= ?"
            args.append(date_from)
        if date_to:
            sql += " AND i.invoice_date <= ?"
            args.append(date_to)
        sql += " ORDER BY i.invoice_date DESC, i.id DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.conn.execute(sql, args)]

    # ---- payments --------------------------------------------------------------
    def payment_add(self, invoice_id, pay_date, amount, mode, reference="", notes=""):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO payments(invoice_id,pay_date,amount,mode,reference,notes,created_at) "
                "VALUES(?,?,?,?,?,?,?)", (invoice_id, pay_date, amount, mode, reference, notes,
                                          datetime.now().isoformat(timespec="seconds"))).lastrowid

    def payment_delete(self, payment_id):
        with self.conn:
            return self.conn.execute("DELETE FROM payments WHERE id=?", (payment_id,)).rowcount > 0

    def payments_for(self, invoice_id):
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM payments WHERE invoice_id=? ORDER BY pay_date, id", (invoice_id,))]

    def payments_all(self, text="", date_from=None, date_to=None):
        sql = ("SELECT p.*, i.invoice_no, c.name AS customer FROM payments p JOIN invoices i ON i.id=p.invoice_id "
               "JOIN customers c ON c.id=i.customer_id WHERE 1=1")
        args = []
        if (text or "").strip():
            like = _like(text.strip())
            sql += " AND (i.invoice_no LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\' OR p.reference LIKE ? ESCAPE '\\')"
            args += [like] * 3
        if date_from:
            sql += " AND p.pay_date >= ?"
            args.append(date_from)
        if date_to:
            sql += " AND p.pay_date <= ?"
            args.append(date_to)
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY p.pay_date DESC, p.id DESC", args)]

    def paid_total(self, invoice_id):
        return self.conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?",
                                 (invoice_id,)).fetchone()[0]

    # ---- e-invoice / e-way bill records ---------------------------------------
    def einvoice_get(self, invoice_id):
        r = self.conn.execute("SELECT * FROM einvoice WHERE invoice_id=?", (invoice_id,)).fetchone()
        return dict(r) if r else None

    def einvoice_set(self, invoice_id, irn, ack_no, ack_date, signed_qr):
        with self.conn:
            self.conn.execute(
                "INSERT INTO einvoice(invoice_id,irn,ack_no,ack_date,signed_qr,updated_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(invoice_id) DO UPDATE SET irn=excluded.irn, ack_no=excluded.ack_no, "
                "ack_date=excluded.ack_date, signed_qr=excluded.signed_qr, updated_at=excluded.updated_at",
                (invoice_id, irn, ack_no, ack_date, signed_qr, datetime.now().isoformat(timespec="seconds")))

    def einvoice_clear(self, invoice_id):
        with self.conn:
            self.conn.execute("DELETE FROM einvoice WHERE invoice_id=?", (invoice_id,))

    EWAY_FIELDS = ("ewb_no", "ewb_date", "valid_upto", "trans_mode", "distance", "vehicle_no", "vehicle_type",
                   "transporter_name", "transporter_id", "trans_doc_no", "trans_doc_date")

    def eway_get(self, invoice_id):
        r = self.conn.execute("SELECT * FROM eway WHERE invoice_id=?", (invoice_id,)).fetchone()
        return dict(r) if r else None

    def eway_set(self, invoice_id, rec):
        vals = [rec.get(f, "" if f not in ("distance",) else 0) for f in self.EWAY_FIELDS]
        cols = ",".join(self.EWAY_FIELDS)
        marks = ",".join("?" * (len(self.EWAY_FIELDS) + 2))
        upd = ",".join("%s=excluded.%s" % (f, f) for f in self.EWAY_FIELDS)
        with self.conn:
            self.conn.execute(
                "INSERT INTO eway(invoice_id,%s,updated_at) VALUES(%s) ON CONFLICT(invoice_id) DO UPDATE SET "
                "%s, updated_at=excluded.updated_at" % (cols, marks, upd),
                [invoice_id] + vals + [datetime.now().isoformat(timespec="seconds")])

    def eway_clear(self, invoice_id):
        with self.conn:
            self.conn.execute("DELETE FROM eway WHERE invoice_id=?", (invoice_id,))

    # ---- report queries ----------------------------------------------------------
    def report_rows(self, kind, date_from, date_to):
        """Raw aggregated rows for the Reports tab (dates are ISO yyyy-mm-dd, inclusive)."""
        a = (date_from, date_to)
        q = self.conn.execute
        W = "i.invoice_date BETWEEN ? AND ?"
        if kind == "daily":
            sql = ("SELECT i.invoice_date AS period, COUNT(*) AS invoices, SUM(i.subtotal + i.shipping_amount) AS taxable, "
                   "SUM(i.total_gst) AS gst, SUM(i.discount_total) AS discount, SUM(i.grand_total) AS total "
                   "FROM invoices i WHERE %s GROUP BY i.invoice_date ORDER BY i.invoice_date" % W)
        elif kind == "monthly":
            sql = ("SELECT substr(i.invoice_date,1,7) AS period, COUNT(*) AS invoices, SUM(i.subtotal + i.shipping_amount) AS taxable, "
                   "SUM(i.total_gst) AS gst, SUM(i.discount_total) AS discount, SUM(i.grand_total) AS total "
                   "FROM invoices i WHERE %s GROUP BY substr(i.invoice_date,1,7) ORDER BY 1" % W)
        elif kind == "gst_rate":
            sql = ("SELECT t.gst_percent AS rate, SUM(t.taxable_value) AS taxable, SUM(t.cgst) AS cgst, "
                   "SUM(t.sgst) AS sgst, SUM(t.igst) AS igst, SUM(t.total_tax) AS tax FROM tax_summary t "
                   "JOIN invoices i ON i.id=t.invoice_id WHERE %s GROUP BY t.gst_percent ORDER BY t.gst_percent" % W)
        elif kind == "hsn":
            sql = ("SELECT t.hsn AS hsn, t.gst_percent AS rate, SUM(t.taxable_value) AS taxable, SUM(t.cgst) AS cgst, "
                   "SUM(t.sgst) AS sgst, SUM(t.igst) AS igst, SUM(t.total_tax) AS tax FROM tax_summary t "
                   "JOIN invoices i ON i.id=t.invoice_id WHERE %s GROUP BY t.hsn, t.gst_percent "
                   "ORDER BY t.hsn, t.gst_percent" % W)
        elif kind == "b2b_b2c":
            sql = ("SELECT CASE WHEN c.gst_no<>'' THEN 'B2B (GSTIN given)' ELSE 'B2C (no GSTIN)' END AS category, "
                   "COUNT(*) AS invoices, SUM(i.subtotal + i.shipping_amount) AS taxable, SUM(i.total_gst) AS gst, "
                   "SUM(i.grand_total) AS total FROM invoices i JOIN customers c ON c.id=i.customer_id "
                   "WHERE %s GROUP BY 1 ORDER BY 1" % W)
        elif kind == "customer":
            sql = ("SELECT c.name AS customer, c.gst_no AS gstin, COUNT(*) AS invoices, SUM(i.grand_total) AS total, "
                   "SUM((SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.invoice_id=i.id)) AS paid "
                   "FROM invoices i JOIN customers c ON c.id=i.customer_id WHERE %s "
                   "GROUP BY lower(c.name), c.gst_no ORDER BY total DESC" % W)
        elif kind == "item":
            sql = ("SELECT it.item_code AS code, it.item_name AS item, SUM(it.qty) AS qty, "
                   "SUM(COALESCE(it.taxable_value, it.amount)) AS taxable, SUM(it.total) AS total "
                   "FROM invoice_items it JOIN invoices i ON i.id=it.invoice_id WHERE %s "
                   "GROUP BY it.item_name ORDER BY total DESC" % W)
        elif kind == "receivable":
            sql = ("SELECT i.invoice_no AS invoice_no, i.invoice_date AS date, c.name AS customer, "
                   "i.grand_total AS total, COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.invoice_id=i.id),0) "
                   "AS paid FROM invoices i JOIN customers c ON c.id=i.customer_id WHERE %s "
                   "AND i.grand_total - COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.invoice_id=i.id),0) > 0.004 "
                   "ORDER BY i.invoice_date" % W)
        else:
            raise ValueError("Unknown report: %s" % kind)
        return [dict(r) for r in q(sql, a)]

    def report_status_rows(self, date_from, date_to):
        return [dict(r) for r in self.conn.execute(
            "SELECT i.grand_total AS total, COALESCE((SELECT SUM(p.amount) FROM payments p WHERE p.invoice_id=i.id),0)"
            " AS paid FROM invoices i WHERE i.invoice_date BETWEEN ? AND ?", (date_from, date_to))]

    # ---- backup / restore primitives -----------------------------------------
    def backup_to(self, dest_path):
        """Consistent online copy of the whole DB using SQLite's backup API."""
        self.conn.commit()
        dst = sqlite3.connect(dest_path)
        try:
            self.conn.backup(dst)
        finally:
            dst.close()

    def restore_from(self, src_path):
        """Replace live DB content with src (page-level copy, no file swapping -> no lock conflicts)."""
        self.conn.commit()
        src = sqlite3.connect(src_path)
        try:
            src.backup(self.conn)
        finally:
            src.close()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.ensure_schema()

    @staticmethod
    def validate_file(path):
        """Return (ok, message) for a candidate backup file. Never raises."""
        try:
            if not os.path.isfile(path):
                return False, "The selected file does not exist."
            if os.path.getsize(path) < 1024:
                return False, "The file is too small to be a valid database backup."
            with open(path, "rb") as fh:
                if fh.read(16) != b"SQLite format 3\x00":
                    return False, "This is not a SQLite database file."
            conn = sqlite3.connect("file:" + pathname2url(os.path.abspath(path)) + "?mode=ro", uri=True)
            try:
                res = conn.execute("PRAGMA integrity_check").fetchone()
                if not res or res[0] != "ok":
                    return False, "The backup file is damaged (integrity check failed)."
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                missing = [t for t in REQUIRED_TABLES if t not in tables]
                if missing:
                    return False, "Not a Jewellery Invoice Maker App backup (missing: %s)." % ", ".join(missing)
                ver = conn.execute("PRAGMA user_version").fetchone()[0]
                if ver > SCHEMA_VERSION:
                    return False, "This backup was made by a newer version of the software."
            finally:
                conn.close()
            return True, "OK"
        except sqlite3.DatabaseError as exc:
            return False, "The file is corrupt or unreadable (%s)." % exc
        except OSError as exc:
            return False, "The file cannot be read (%s)." % exc


# ==========================================================================
#  SECTION 3B - USER LOGIN / ADMIN (separate users.db; stdlib only)
# ==========================================================================
PBKDF2_ITERATIONS = 200_000
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 5


class AuthError(Exception):
    """Raised for rule violations in user administration (shown to the admin)."""


def _parse_iso_date(text):
    try:
        return datetime.strptime((text or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


class AuthStore:
    """Users, hashed passwords, validity dates and login history.

    Kept in its own file (database/users.db) so that 'Restore Data' never brings back an expired user.
    Passwords are stored only as salted PBKDF2-HMAC-SHA256 hashes.
    Administrators always have access; normal users can log in only from start date to end date (inclusive).
    NOTE: this is an access convenience for the shop, not tamper-proof licensing."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                full_name TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT 'user',
                pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL, pw_iter INTEGER NOT NULL,
                start_date TEXT, end_date TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                failed_count INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                created_at TEXT, last_login TEXT
            );
            CREATE TABLE IF NOT EXISTS login_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                at TEXT NOT NULL, username TEXT NOT NULL, ok INTEGER NOT NULL, note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """)
        self.conn.commit()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    # ---- password hashing
    @staticmethod
    def _hash(password, salt_hex, iterations):
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), iterations).hex()

    @classmethod
    def _new_hash(cls, password):
        salt = os.urandom(16).hex()
        return salt, cls._hash(password, salt, PBKDF2_ITERATIONS), PBKDF2_ITERATIONS

    @staticmethod
    def check_password_rules(password):
        if len(password or "") < 6:
            raise AuthError("Password must be at least 6 characters.")

    @staticmethod
    def _clean_username(name):
        name = (name or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{3,40}", name):
            raise AuthError("Login ID must be 3-40 characters: letters, digits and _ . @ - only.")
        return name

    def _check_dates(self, role, start, end):
        if role == "admin":
            return start or None, end or None
        s, e = _parse_iso_date(start), _parse_iso_date(end)
        if not s or not e:
            raise AuthError("Start date and end date are required for a user.")
        if e < s:
            raise AuthError("End date cannot be before the start date.")
        return s.isoformat(), e.isoformat()

    # ---- queries
    def has_admin(self):
        return self.conn.execute("SELECT 1 FROM users WHERE role='admin' AND active=1").fetchone() is not None

    def list_users(self):
        return [dict(r) for r in self.conn.execute("SELECT * FROM users ORDER BY role, username COLLATE NOCASE")]

    def get_user(self, user_id):
        r = self.conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(r) if r else None

    def login_history(self, limit=200):
        return [dict(r) for r in self.conn.execute("SELECT * FROM login_log ORDER BY id DESC LIMIT ?", (limit,))]

    @staticmethod
    def validity_status(user, today=None):
        """'admin', 'active', 'expired', 'not started', 'disabled'"""
        today = today or date.today()
        if not user["active"]:
            return "disabled"
        if user["role"] == "admin":
            return "admin"
        s, e = _parse_iso_date(user["start_date"]), _parse_iso_date(user["end_date"])
        if s and today < s:
            return "not started"
        if e and today > e:
            return "expired"
        return "active"

    @staticmethod
    def days_left(user, today=None):
        if user["role"] == "admin":
            return None
        e = _parse_iso_date(user["end_date"])
        return (e - (today or date.today())).days if e else None

    # ---- administration
    def create_user(self, username, password, role="user", full_name="", start_date="", end_date=""):
        username = self._clean_username(username)
        if role not in ("admin", "user"):
            raise AuthError("Role must be admin or user.")
        self.check_password_rules(password)
        start_date, end_date = self._check_dates(role, start_date, end_date)
        if self.conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise AuthError("Login ID '%s' already exists." % username)
        salt, h, it = self._new_hash(password)
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO users(username,full_name,role,pw_salt,pw_hash,pw_iter,start_date,end_date,active,created_at)"
                " VALUES(?,?,?,?,?,?,?,?,1,?)", (username, (full_name or "").strip(), role, salt, h, it,
                                                  start_date, end_date, datetime.now().isoformat(timespec="seconds")))
        return cur.lastrowid

    def _other_admins(self, user_id):
        return self.conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id<>?",
                                 (user_id,)).fetchone()[0]

    def update_user(self, user_id, full_name=None, role=None, start_date=None, end_date=None, active=None):
        u = self.get_user(user_id)
        if not u:
            raise AuthError("User not found.")
        role = role or u["role"]
        active = u["active"] if active is None else int(bool(active))
        if u["role"] == "admin" and (role != "admin" or not active) and self._other_admins(user_id) == 0:
            raise AuthError("There must be at least one active administrator.")
        sd = u["start_date"] if start_date is None else start_date
        ed = u["end_date"] if end_date is None else end_date
        sd, ed = self._check_dates(role, sd, ed)
        with self.conn:
            self.conn.execute("UPDATE users SET full_name=?,role=?,start_date=?,end_date=?,active=?,failed_count=0,"
                              "locked_until=NULL WHERE id=?",
                              (u["full_name"] if full_name is None else full_name.strip(), role, sd, ed, active,
                               user_id))

    def set_password(self, user_id, new_password):
        self.check_password_rules(new_password)
        salt, h, it = self._new_hash(new_password)
        with self.conn:
            self.conn.execute("UPDATE users SET pw_salt=?,pw_hash=?,pw_iter=?,failed_count=0,locked_until=NULL "
                              "WHERE id=?", (salt, h, it, user_id))

    def change_own_password(self, user_id, old_password, new_password):
        u = self.get_user(user_id)
        if not u or not hmac.compare_digest(self._hash(old_password, u["pw_salt"], u["pw_iter"]), u["pw_hash"]):
            raise AuthError("Current password is incorrect.")
        self.set_password(user_id, new_password)

    def delete_user(self, user_id):
        u = self.get_user(user_id)
        if not u:
            return False
        if u["role"] == "admin" and self._other_admins(user_id) == 0:
            raise AuthError("The last administrator cannot be deleted.")
        with self.conn:
            self.conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        return True

    # ---- login
    def _log(self, username, ok, note=""):
        with self.conn:
            self.conn.execute("INSERT INTO login_log(at,username,ok,note) VALUES(?,?,?,?)",
                              (datetime.now().isoformat(timespec="seconds"), username, int(ok), note))

    def _clock_rolled_back(self, now):
        r = self.conn.execute("SELECT value FROM meta WHERE key='last_seen'").fetchone()
        try:
            last = datetime.fromisoformat(r[0]) if r else None
        except ValueError:
            last = None
        return bool(last) and now < last - timedelta(hours=1)

    def touch_clock(self, now=None):
        """Remember the latest time the app has seen (used to notice a PC clock set back)."""
        now = now or datetime.now()
        r = self.conn.execute("SELECT value FROM meta WHERE key='last_seen'").fetchone()
        try:
            last = datetime.fromisoformat(r[0]) if r else None
        except ValueError:
            last = None
        if not last or now > last:
            with self.conn:
                self.conn.execute("INSERT INTO meta(key,value) VALUES('last_seen',?) "
                                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                  (now.isoformat(timespec="seconds"),))

    def access_problem(self, user, now=None):
        """Return None if the user may use the app now, otherwise a message."""
        now = now or datetime.now()
        if not user["active"]:
            return "This login has been disabled. Please contact your administrator."
        if user["role"] == "admin":
            return None
        if self._clock_rolled_back(now):
            return ("The computer's date/time appears to have been set back. "
                    "Please correct the system date or contact your administrator.")
        st = self.validity_status(user, now.date())
        if st == "not started":
            return "This login becomes valid on %s." % iso_to_display(user["start_date"])
        if st == "expired":
            return "This login expired on %s. Please contact your administrator to renew it." % iso_to_display(
                user["end_date"])
        return None

    def authenticate(self, username, password, now=None):
        """Returns (user_dict or None, message)."""
        now = now or datetime.now()
        username = (username or "").strip()
        r = self.conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not r:
            self._log(username, False, "unknown login id")
            return None, "Incorrect login ID or password."
        u = dict(r)
        if u["locked_until"]:
            try:
                if now < datetime.fromisoformat(u["locked_until"]):
                    self._log(username, False, "locked")
                    return None, "Too many wrong attempts. Try again after %s." % datetime.fromisoformat(
                        u["locked_until"]).strftime("%H:%M")
            except ValueError:
                pass
        good = hmac.compare_digest(self._hash(password or "", u["pw_salt"], u["pw_iter"]), u["pw_hash"])
        if not good:
            fails = u["failed_count"] + 1
            lock = None
            if fails >= MAX_FAILED_LOGINS:
                lock = (now + timedelta(minutes=LOCKOUT_MINUTES)).isoformat(timespec="seconds")
                fails = 0
            with self.conn:
                self.conn.execute("UPDATE users SET failed_count=?, locked_until=? WHERE id=?", (fails, lock, u["id"]))
            self._log(username, False, "wrong password")
            return None, "Incorrect login ID or password."
        problem = self.access_problem(u, now)
        if problem:
            self._log(username, False, problem)
            return None, problem
        with self.conn:
            self.conn.execute("UPDATE users SET failed_count=0, locked_until=NULL, last_login=? WHERE id=?",
                              (now.isoformat(timespec="seconds"), u["id"]))
        self.touch_clock(now)
        self._log(username, True, "login")
        return self.get_user(u["id"]), ""


# ==========================================================================
#  SECTION 4 - PDF / HTML RENDERERS (one document model -> preview, PDF, print)
# ==========================================================================

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
    from reportlab.lib.utils import ImageReader
    from reportlab.graphics.shapes import Drawing, Rect
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer,
                                    Image as RLImage, KeepTogether, HRFlowable)
    REPORTLAB_OK = True
except ImportError:      # reported to the user at startup
    REPORTLAB_OK = False

C_BLUE, C_RED, C_LIGHT, C_GRID = "#1F4E9C", "#C62828", "#EEF3FB", "#B7C6E4"


def doc_title(doc):
    return "TAX INVOICE" if doc["seller"].get("gst_no") else "INVOICE"


def _multiline(text):
    return "<br/>".join(xml_escape(p) for p in (text or "").splitlines()) if text else ""


def qr_matrix(value):
    """QR code as a list of rows of booleans (True = dark). None if it cannot be encoded."""
    try:
        from reportlab.graphics.barcode import qrencoder
        q = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
        q.addData(value)
        q.make()
        n = q.getModuleCount()
        return [[bool(q.isDark(r, c)) for c in range(n)] for r in range(n)]
    except Exception:
        return None


def _seller_state_line(s):
    bits = []
    if s.get("state"):
        bits.append("<b>State:</b>&nbsp;%s" % xml_escape(s["state"]))
    if s.get("state_code"):
        bits.append("<b>Code:</b>&nbsp;%s" % xml_escape(s["state_code"]))
    return "  |  ".join(bits)


class InvoicePdfRenderer:
    """Builds the professional A4 GST tax invoice with ReportLab."""

    def render(self, doc, out_path):
        if not REPORTLAB_OK:
            raise RuntimeError("The 'reportlab' package is not installed.")
        W = 190 * mm
        base = ParagraphStyle("base", fontName="Helvetica", fontSize=8.4, leading=10.6)
        small = ParagraphStyle("small", parent=base, fontSize=7.4, leading=9.4)
        right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
        rbold = ParagraphStyle("rbold", parent=right, fontName="Helvetica-Bold")
        center = ParagraphStyle("center", parent=base, alignment=TA_CENTER)
        head_c = ParagraphStyle("headc", parent=base, fontName="Helvetica-Bold", textColor=colors.white,
                                alignment=TA_CENTER, fontSize=7.8, leading=9.5)
        head_l = ParagraphStyle("headl", parent=head_c, alignment=TA_LEFT)
        title_st = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=13,
                                  textColor=colors.HexColor(C_RED), alignment=TA_CENTER, leading=16)
        trade_st = ParagraphStyle("trade", parent=base, fontName="Helvetica-Bold", fontSize=17,
                                  textColor=colors.HexColor(C_BLUE), alignment=TA_CENTER, leading=21)
        seller_st = ParagraphStyle("seller", parent=base, alignment=TA_CENTER, leading=11.5)
        lab = ParagraphStyle("lab", parent=base, textColor=colors.HexColor(C_BLUE), fontName="Helvetica-Bold")

        s = doc["seller"]
        story = []

        # ---- seller header (+ optional logo)
        info = [Paragraph(xml_escape(s["name"] or ""), trade_st)]
        if s.get("address"):
            info.append(Paragraph(_multiline(s["address"]), seller_st))
        meta_bits = []
        if s.get("gst_no"):
            meta_bits.append("<b>GSTIN:</b>&nbsp;" + xml_escape(s["gst_no"]))
        if s.get("phone"):
            meta_bits.append("<b>Ph:</b>&nbsp;" + xml_escape(s["phone"]).replace(" ", "&nbsp;"))
        if meta_bits:
            info.append(Paragraph("  |  ".join(meta_bits), seller_st))
        sl = _seller_state_line(s)
        if sl:
            info.append(Paragraph(sl, seller_st))
        if s.get("email"):
            info.append(Paragraph("<b>Email:</b> " + xml_escape(s["email"]), seller_st))
        logo = None
        if s.get("logo_bytes"):
            try:
                import io
                rdr = ImageReader(io.BytesIO(s["logo_bytes"]))
                iw, ih = rdr.getSize()
                h = 24 * mm
                w = h * iw / float(ih)
                if w > 40 * mm:
                    w, h = 40 * mm, 40 * mm * ih / float(iw)
                logo = RLImage(io.BytesIO(s["logo_bytes"]), width=w, height=h)
            except Exception:
                logo = None
        if logo is not None:
            hdr = Table([[logo, info, ""]], colWidths=[42 * mm, W - 84 * mm, 42 * mm])
            hdr.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        else:
            hdr = Table([[info]], colWidths=[W])
        hdr.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story += [hdr, Spacer(1, 2 * mm),
                  HRFlowable(width="100%", thickness=2.2, color=colors.HexColor(C_BLUE), spaceAfter=1),
                  HRFlowable(width="100%", thickness=1, color=colors.HexColor(C_RED), spaceAfter=3),
                  Paragraph(doc_title(doc), title_st), Spacer(1, 2 * mm)]

        # ---- e-invoice block (IRN / Ack / QR) when recorded
        ein = doc.get("einvoice")
        if ein:
            irn_txt = [Paragraph("<b>IRN:</b> " + xml_escape(ein["irn"]), small),
                       Paragraph("<b>Ack No:</b> %s &nbsp;&nbsp; <b>Ack Date:</b> %s" % (
                           xml_escape(ein.get("ack_no") or "-"), xml_escape(ein.get("ack_date") or "-")), small)]
            qm = qr_matrix(ein["signed_qr"]) if ein.get("signed_qr") else None
            if qm:
                n = len(qm)
                size = 26 * mm
                dr = Drawing(size, size)
                cell = size / float(n)
                for r in range(n):
                    for c in range(n):
                        if qm[r][c]:
                            dr.add(Rect(c * cell, size - (r + 1) * cell, cell, cell, fillColor=colors.black,
                                        strokeColor=None, strokeWidth=0))
                eb = Table([[irn_txt, dr]], colWidths=[W - 30 * mm, 30 * mm])
            else:
                eb = Table([[irn_txt]], colWidths=[W])
            eb.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_GRID)),
                                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            story += [eb, Spacer(1, 2 * mm)]

        # ---- bill-to + invoice meta
        c = doc["customer"]
        bill = [Paragraph("<b>BILL TO / BUYER</b>", lab),
                Paragraph("<b>%s</b>" % xml_escape(c["name"] or ""), base)]
        if c.get("address"):
            bill.append(Paragraph(_multiline(c["address"]), base))
        loc = ", ".join(x for x in (c.get("city"), c.get("pincode")) if x)
        if loc:
            bill.append(Paragraph(xml_escape(loc), base))
        if doc.get("customer_state"):
            bill.append(Paragraph("State: %s (%s)" % (xml_escape(doc["customer_state"]), c["state_code"]), base))
        if c.get("gst"):
            bill.append(Paragraph("GSTIN: " + xml_escape(c["gst"]), base))
        if c.get("mobile"):
            bill.append(Paragraph("Mobile: " + xml_escape(c["mobile"]), base))
        if c.get("email"):
            bill.append(Paragraph("Email: " + xml_escape(c["email"]), base))
        pos = ("%s (%s)" % (doc["place_of_supply_name"], doc["place_of_supply"])) if doc["place_of_supply"] else "-"
        meta = [Paragraph("<b>Invoice No:</b> " + xml_escape(doc["invoice_no"]), base),
                Paragraph("<b>Date:</b> " + xml_escape(doc["date_display"]), base),
                Paragraph("<b>Place of Supply:</b> " + xml_escape(pos), base),
                Paragraph("<b>Supply:</b> " + ("Inter-state (IGST)" if doc["is_igst"] else
                                               "Intra-state (CGST + SGST)"), base)]
        if doc.get("eway"):
            meta.append(Paragraph("<b>E-Way Bill No:</b> " + xml_escape(doc["eway"]["ewb_no"]), base))
        bm = Table([[bill, meta]], colWidths=[W * 0.58, W * 0.42])
        bm.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_GRID)),
            ("LINEAFTER", (0, 0), (0, 0), 0.7, colors.HexColor(C_GRID)),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(C_LIGHT)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story += [bm, Spacer(1, 3 * mm)]

        # ---- item table
        cw = [8 * mm, 50 * mm, 14 * mm, 11 * mm, 19 * mm, 15 * mm, 22 * mm, 11 * mm, 18 * mm, 22 * mm]
        rows = [[Paragraph("Sl", head_c), Paragraph("Item Description", head_l), Paragraph("HSN", head_c),
                 Paragraph("Qty", head_c), Paragraph("Rate", head_c), Paragraph("Disc", head_c),
                 Paragraph("Taxable Value", head_c), Paragraph("GST %", head_c), Paragraph("GST Amt", head_c),
                 Paragraph("Total", head_c)]]
        for ln in doc["lines"]:
            desc = xml_escape(ln["name"])
            if ln.get("code"):
                desc += "<br/><font size='6.8' color='#666666'>Code: %s</font>" % xml_escape(ln["code"])
            if D(ln["disc_amt"]) > 0:
                disc = "%s<br/><font size='6.8' color='#666666'>(%s%%)</font>" % (
                    fmt_money(ln["disc_amt"]), fmt_num(ln["disc_pct"], 2))
            else:
                disc = "-"
            rows.append([Paragraph(str(ln["sl"]), center), Paragraph(desc, base),
                         Paragraph(xml_escape(ln.get("hsn") or ""), center), Paragraph(fmt_num(ln["qty"]), center),
                         Paragraph(fmt_money(ln["rate"]), right), Paragraph(disc, right),
                         Paragraph(fmt_money(ln["taxable"]), right), Paragraph(fmt_num(ln["gst"], 2), center),
                         Paragraph(fmt_money(ln["gst_amount"]), right), Paragraph(fmt_money(ln["total"]), rbold)])
        if D(doc["shipping"]) > 0:
            sh_tax = doc["shipping_gst_amount"]
            rows.append([Paragraph(str(len(doc["lines"]) + 1), center),
                         Paragraph("Shipping charges<br/><font size='6.8' color='#666666'>Service</font>", base),
                         Paragraph(xml_escape(doc.get("shipping_sac") or ""), center), Paragraph("1", center),
                         Paragraph(fmt_money(doc["shipping"]), right), Paragraph("-", right),
                         Paragraph(fmt_money(doc["shipping"]), right),
                         Paragraph(fmt_num(doc["shipping_gst"], 2), center), Paragraph(fmt_money(sh_tax), right),
                         Paragraph(fmt_money(D(doc["shipping"]) + D(sh_tax)), rbold)])
        it = Table(rows, colWidths=cw, repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(C_BLUE)),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_BLUE)),
              ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor(C_GRID)),
              ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
              ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for r in range(2, len(rows), 2):
            st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F6F9FE")))
        it.setStyle(TableStyle(st))
        story += [it, Spacer(1, 3 * mm)]

        # ---- HSN-wise tax summary (left) + totals (right)
        if doc["is_igst"]:
            th = ["HSN / SAC", "Taxable Value", "Rate %", "IGST", "Total Tax"]
            trs = [[t.get("hsn") or "-", fmt_money(t["taxable"]), fmt_num(t["gst"], 2), fmt_money(t["igst"]),
                    fmt_money(t["tax"])] for t in doc["tax_rows"]]
            tcw = [24 * mm, 30 * mm, 14 * mm, 26 * mm, 26 * mm]
            tot_gst_row = ["Total", fmt_money(doc["subtotal"]), "", fmt_money(doc["total_igst"]),
                           fmt_money(doc["total_gst"])]
        else:
            th = ["HSN / SAC", "Taxable Value", "Rate %", "CGST", "SGST", "Total Tax"]
            trs = [[t.get("hsn") or "-", fmt_money(t["taxable"]), fmt_num(t["gst"], 2), fmt_money(t["cgst"]),
                    fmt_money(t["sgst"]), fmt_money(t["tax"])] for t in doc["tax_rows"]]
            tcw = [20 * mm, 26 * mm, 12 * mm, 20 * mm, 20 * mm, 22 * mm]
            tot_gst_row = ["Total", fmt_money(doc["subtotal"]), "", fmt_money(doc["total_cgst"]),
                           fmt_money(doc["total_sgst"]), fmt_money(doc["total_gst"])]
        trows = [[Paragraph(x, head_c) for x in th]] + [[Paragraph(x, right) for x in r] for r in trs]
        trows.append([Paragraph("<b>%s</b>" % x, right) for x in tot_gst_row])
        tax_tbl = Table(trows, colWidths=tcw)
        tax_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(C_BLUE)),
            ("BACKGROUND", (0, len(trows) - 1), (-1, -1), colors.HexColor(C_LIGHT)),
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_BLUE)),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor(C_GRID)),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
        left = [Paragraph("<b>Tax Summary (HSN-wise)</b>", ParagraphStyle("ts", parent=base,
                          textColor=colors.HexColor(C_BLUE))), Spacer(1, 1 * mm), tax_tbl]

        grand_st = ParagraphStyle("grand", parent=rbold, fontSize=10, textColor=colors.white, leading=13)
        grand_l = ParagraphStyle("grandl", parent=grand_st, alignment=TA_LEFT)
        tot_rows = [[Paragraph("Items Total", base), Paragraph(fmt_money(doc["items_gross"]), right)]]
        if D(doc["discount_total"]) > 0:
            tot_rows.append([Paragraph("Less: Discount", base),
                             Paragraph("- " + fmt_money(doc["discount_total"]), right)])
        if D(doc["shipping"]) > 0:
            tot_rows.append([Paragraph("Shipping Charges", base), Paragraph(fmt_money(doc["shipping"]), right)])
        tot_rows.append([Paragraph("<b>Taxable Value</b>", base), Paragraph("<b>%s</b>" % fmt_money(doc["subtotal"]), right)])
        if doc["is_igst"]:
            tot_rows.append([Paragraph("IGST", base), Paragraph(fmt_money(doc["total_igst"]), right)])
        else:
            tot_rows.append([Paragraph("CGST", base), Paragraph(fmt_money(doc["total_cgst"]), right)])
            tot_rows.append([Paragraph("SGST", base), Paragraph(fmt_money(doc["total_sgst"]), right)])
        if D(doc["round_off"]) != 0:
            tot_rows.append([Paragraph("Round Off", base), Paragraph(fmt_money(doc["round_off"]), right)])
        tot_rows.append([Paragraph("GRAND TOTAL", grand_l), Paragraph("Rs. " + fmt_money(doc["grand_total"]), grand_st)])
        tot = Table(tot_rows, colWidths=[32 * mm, 38 * mm])
        tot.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_BLUE)),
            ("BACKGROUND", (0, len(tot_rows) - 1), (-1, len(tot_rows) - 1), colors.HexColor(C_RED)),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        two = Table([[left, tot]], colWidths=[W - 70 * mm, 70 * mm])
        two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story += [two, Spacer(1, 3 * mm),
                  Paragraph("<b>Amount in words:</b> " + xml_escape(doc["words"]), base), Spacer(1, 2 * mm)]
        if doc.get("notes"):
            story += [Paragraph("<b>Notes:</b> " + _multiline(doc["notes"]), base), Spacer(1, 2 * mm)]
        story.append(Spacer(1, 2 * mm))

        # ---- footer: bank details + terms/declaration + signature
        bank = [Paragraph("Bank Details", lab), Paragraph(_multiline(doc["bank"]) or "-", small)]
        decl = [Paragraph("Declaration", lab), Paragraph(_multiline(doc["declaration"]) or "-", small)]
        if doc.get("terms"):
            decl += [Spacer(1, 1.5 * mm), Paragraph("Terms &amp; Conditions", lab),
                     Paragraph(_multiline(doc["terms"]), small)]
        sign = [Paragraph("For <b>%s</b>" % xml_escape(s["name"] or ""), ParagraphStyle(
                "sg", parent=base, alignment=TA_RIGHT)), Spacer(1, 13 * mm),
                Paragraph("Authorised Signatory", right)]
        ft = Table([[bank, decl, sign]], colWidths=[W * 0.30, W * 0.42, W * 0.28])
        ft.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(C_BLUE)),
            ("LINEAFTER", (0, 0), (1, 0), 0.5, colors.HexColor(C_GRID)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(KeepTogether([ft, Spacer(1, 2 * mm),
                                   Paragraph("This is a computer generated invoice.", ParagraphStyle(
                                       "cg", parent=small, alignment=TA_CENTER, textColor=colors.grey))]))

        def on_page(canvas, d):
            canvas.saveState()
            canvas.setStrokeColor(colors.HexColor(C_RED))
            canvas.setLineWidth(0.8)
            canvas.line(10 * mm, 9 * mm, A4[0] - 10 * mm, 9 * mm)
            canvas.setFont("Helvetica", 7)
            canvas.setFillColor(colors.grey)
            canvas.drawString(10 * mm, 5.5 * mm, "%s  |  %s" % (doc["invoice_no"], doc["seller"]["name"]))
            canvas.drawRightString(A4[0] - 10 * mm, 5.5 * mm, "Page %d" % d.page)
            canvas.restoreState()

        tmp = out_path + ".tmp"
        pdf = SimpleDocTemplate(tmp, pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm,
                                topMargin=10 * mm, bottomMargin=14 * mm,
                                title="Invoice " + doc["invoice_no"], author=s["name"] or APP_NAME)
        pdf.build(story, onFirstPage=on_page, onLaterPages=on_page)
        os.replace(tmp, out_path)
        return out_path


class InvoiceHtmlRenderer:
    """On-screen preview with the same layout/content as the PDF."""

    def render(self, doc, logo_resource_name=None, qr_resource_name=None):
        e = html.escape

        def ml(t):
            return "<br>".join(e(p) for p in (t or "").splitlines())
        s, c = doc["seller"], doc["customer"]
        th = 'style="background-color:%s;color:#fff;padding:4px;" ' % C_BLUE
        cell = 'style="padding:3px 4px;border-bottom:1px solid %s;"' % C_GRID
        meta = []
        if s.get("gst_no"):
            meta.append("<b>GSTIN:</b> " + e(s["gst_no"]))
        if s.get("phone"):
            meta.append("<b>Ph:</b> " + e(s["phone"]))
        state_line = ""
        if s.get("state"):
            state_line = "<br><b>State:</b> %s | <b>Code:</b> %s" % (e(s["state"]), e(s.get("state_code") or ""))
        if s.get("email"):
            state_line += "<br><b>Email:</b> " + e(s["email"])
        logo = ('<td width="20%%" align="left"><img src="%s" height="60"></td>' % logo_resource_name
                if logo_resource_name else "")
        out = ['<html><body style="font-family:Arial,Helvetica,sans-serif;font-size:10pt;color:#222;">']
        out.append('<table width="100%%" cellspacing="0"><tr>%s<td align="center">'
                   '<span style="font-size:17pt;font-weight:bold;color:%s;">%s</span><br>%s<br>%s%s</td>%s</tr></table>'
                   % (logo, C_BLUE, e(s["name"] or ""), ml(s.get("address")), "  |  ".join(meta), state_line,
                      '<td width="20%"></td>' if logo_resource_name else ""))
        out.append('<hr style="color:%s">' % C_RED)
        out.append('<p align="center" style="color:%s;font-size:13pt;font-weight:bold;margin:2px;">%s</p>'
                   % (C_RED, doc_title(doc)))
        ein = doc.get("einvoice")
        if ein:
            qr = ('<td width="90" align="right"><img src="%s" width="80" height="80"></td>' % qr_resource_name
                  if qr_resource_name else "")
            out.append('<table width="100%%" cellspacing="0" cellpadding="4" style="border:1px solid %s;"><tr>'
                       '<td style="font-size:8pt;"><b>IRN:</b> %s<br><b>Ack No:</b> %s &nbsp; <b>Ack Date:</b> %s</td>'
                       '%s</tr></table><br>' % (C_GRID, e(ein["irn"]), e(ein.get("ack_no") or "-"),
                                                e(ein.get("ack_date") or "-"), qr))
        pos = ("%s (%s)" % (doc["place_of_supply_name"], doc["place_of_supply"])) if doc["place_of_supply"] else "-"
        buyer = "<b>%s</b>" % e(c["name"] or "")
        if c.get("address"):
            buyer += "<br>" + ml(c["address"])
        loc = ", ".join(x for x in (c.get("city"), c.get("pincode")) if x)
        if loc:
            buyer += "<br>" + e(loc)
        if doc.get("customer_state"):
            buyer += "<br>State: %s (%s)" % (e(doc["customer_state"]), e(c["state_code"]))
        if c.get("gst"):
            buyer += "<br>GSTIN: " + e(c["gst"])
        if c.get("mobile"):
            buyer += "<br>Mobile: " + e(c["mobile"])
        if c.get("email"):
            buyer += "<br>Email: " + e(c["email"])
        right_meta = ("<b>Invoice No:</b> %s<br><b>Date:</b> %s<br><b>Place of Supply:</b> %s<br><b>Supply:</b> %s"
                      % (e(doc["invoice_no"]), e(doc["date_display"]), e(pos),
                         "Inter-state (IGST)" if doc["is_igst"] else "Intra-state (CGST + SGST)"))
        if doc.get("eway"):
            right_meta += "<br><b>E-Way Bill No:</b> " + e(doc["eway"]["ewb_no"])
        out.append('<table width="100%%" cellspacing="0" cellpadding="6" style="background-color:%s;">'
                   '<tr><td width="58%%" valign="top"><b style="color:%s;">BILL TO / BUYER</b><br>%s</td>'
                   '<td valign="top">%s</td></tr></table><br>' % (C_LIGHT, C_BLUE, buyer, right_meta))
        out.append('<table width="100%%" cellspacing="0" cellpadding="0" style="border:1px solid %s; border-collapse:collapse;">' % C_BLUE)
        out.append("<tr>" + "".join('<td %salign="%s">%s</td>' % (th, a, h) for h, a in (
            ("Sl", "center"), ("Item Description", "left"), ("HSN", "center"), ("Qty", "center"),
            ("Rate", "right"), ("Disc", "right"), ("Taxable Value", "right"), ("GST %", "center"),
            ("GST Amt", "right"), ("Total", "right"))) + "</tr>")

        def row(i, sl, desc, hsn, qty, rate, disc, taxable, gst, gamt, total):
            bg = ' bgcolor="#F6F9FE"' if i % 2 else ""
            return ("<tr%s><td %s align='center'>%s</td><td %s>%s</td><td %s align='center'>%s</td>"
                    "<td %s align='center'>%s</td><td %s align='right'>%s</td><td %s align='right'>%s</td>"
                    "<td %s align='right'>%s</td><td %s align='center'>%s</td><td %s align='right'>%s</td>"
                    "<td %s align='right'><b>%s</b></td></tr>" % (
                        bg, cell, sl, cell, desc, cell, hsn, cell, qty, cell, rate, cell, disc, cell, taxable,
                        cell, gst, cell, gamt, cell, total))
        for i, ln in enumerate(doc["lines"]):
            desc = e(ln["name"])
            if ln.get("code"):
                desc += "<br><span style='font-size:7pt;color:#666;'>Code: %s</span>" % e(ln["code"])
            disc = ("%s<br><span style='font-size:7pt;color:#666;'>(%s%%)</span>" % (
                fmt_money(ln["disc_amt"]), fmt_num(ln["disc_pct"], 2))) if D(ln["disc_amt"]) > 0 else "-"
            out.append(row(i, ln["sl"], desc, e(ln.get("hsn") or ""), fmt_num(ln["qty"]), fmt_money(ln["rate"]), disc,
                           fmt_money(ln["taxable"]), fmt_num(ln["gst"], 2), fmt_money(ln["gst_amount"]),
                           fmt_money(ln["total"])))
        if D(doc["shipping"]) > 0:
            out.append(row(len(doc["lines"]), len(doc["lines"]) + 1,
                           "Shipping charges<br><span style='font-size:7pt;color:#666;'>Service</span>",
                           e(doc.get("shipping_sac") or ""), "1", fmt_money(doc["shipping"]), "-",
                           fmt_money(doc["shipping"]), fmt_num(doc["shipping_gst"], 2),
                           fmt_money(doc["shipping_gst_amount"]),
                           fmt_money(D(doc["shipping"]) + D(doc["shipping_gst_amount"]))))
        if not doc["lines"]:
            out.append('<tr><td colspan="10" align="center" style="padding:14px;color:#888;">No items yet</td></tr>')
        out.append("</table><br>")
        # tax summary + totals
        if doc["is_igst"]:
            heads = ["HSN / SAC", "Taxable Value", "Rate %", "IGST", "Total Tax"]
            body = [[e(t.get("hsn") or "-"), fmt_money(t["taxable"]), fmt_num(t["gst"], 2), fmt_money(t["igst"]),
                     fmt_money(t["tax"])] for t in doc["tax_rows"]]
            body.append(["<b>Total</b>", "<b>%s</b>" % fmt_money(doc["subtotal"]), "",
                         "<b>%s</b>" % fmt_money(doc["total_igst"]), "<b>%s</b>" % fmt_money(doc["total_gst"])])
        else:
            heads = ["HSN / SAC", "Taxable Value", "Rate %", "CGST", "SGST", "Total Tax"]
            body = [[e(t.get("hsn") or "-"), fmt_money(t["taxable"]), fmt_num(t["gst"], 2), fmt_money(t["cgst"]),
                     fmt_money(t["sgst"]), fmt_money(t["tax"])] for t in doc["tax_rows"]]
            body.append(["<b>Total</b>", "<b>%s</b>" % fmt_money(doc["subtotal"]), "",
                         "<b>%s</b>" % fmt_money(doc["total_cgst"]), "<b>%s</b>" % fmt_money(doc["total_sgst"]),
                         "<b>%s</b>" % fmt_money(doc["total_gst"])])
        tx = ['<b style="color:%s;">Tax Summary (HSN-wise)</b><table width="100%%" cellspacing="0" cellpadding="3" '
              'style="border:1px solid %s; border-collapse:collapse;"><tr>%s</tr>' % (
                  C_BLUE, C_BLUE, "".join('<td %salign="right">%s</td>' % (th, h) for h in heads))]
        for r in body:
            tx.append("<tr>%s</tr>" % "".join("<td %s align='right'>%s</td>" % (cell, v) for v in r))
        tx.append("</table>")
        tot = ['<table width="100%%" cellspacing="0" cellpadding="4" style="border:1px solid %s; border-collapse:collapse;">' % C_BLUE,
               "<tr><td>Items Total</td><td align='right'>%s</td></tr>" % fmt_money(doc["items_gross"])]
        if D(doc["discount_total"]) > 0:
            tot.append("<tr><td>Less: Discount</td><td align='right'>- %s</td></tr>" % fmt_money(doc["discount_total"]))
        if D(doc["shipping"]) > 0:
            tot.append("<tr><td>Shipping Charges</td><td align='right'>%s</td></tr>" % fmt_money(doc["shipping"]))
        tot.append("<tr><td><b>Taxable Value</b></td><td align='right'><b>%s</b></td></tr>" % fmt_money(doc["subtotal"]))
        if doc["is_igst"]:
            tot.append("<tr><td>IGST</td><td align='right'>%s</td></tr>" % fmt_money(doc["total_igst"]))
        else:
            tot.append("<tr><td>CGST</td><td align='right'>%s</td></tr>" % fmt_money(doc["total_cgst"]))
            tot.append("<tr><td>SGST</td><td align='right'>%s</td></tr>" % fmt_money(doc["total_sgst"]))
        if D(doc["round_off"]) != 0:
            tot.append("<tr><td>Round Off</td><td align='right'>%s</td></tr>" % fmt_money(doc["round_off"]))
        tot.append("<tr bgcolor='%s'><td style='color:#fff;'><b>GRAND TOTAL</b></td><td align='right' "
                   "style='color:#fff;'><b>Rs. %s</b></td></tr></table>" % (C_RED, fmt_money(doc["grand_total"])))
        out.append('<table width="100%%"><tr><td width="64%%" valign="top">%s</td><td width="3%%"></td>'
                   '<td valign="top">%s</td></tr></table>' % ("".join(tx), "".join(tot)))
        out.append("<p><b>Amount in words:</b> %s</p>" % e(doc["words"]))
        if doc.get("notes"):
            out.append("<p><b>Notes:</b> %s</p>" % ml(doc["notes"]))
        decl = "<b style='color:%s;'>Declaration</b><br>%s" % (C_BLUE, ml(doc["declaration"]) or "-")
        if doc.get("terms"):
            decl += "<br><b style='color:%s;'>Terms &amp; Conditions</b><br>%s" % (C_BLUE, ml(doc["terms"]))
        out.append('<table width="100%%" cellspacing="0" cellpadding="6" style="border:1px solid %s; border-collapse:collapse;"><tr>'
                   '<td width="30%%" valign="top"><b style="color:%s;">Bank Details</b><br>%s</td>'
                   '<td width="42%%" valign="top">%s</td>'
                   '<td valign="top" align="right">For <b>%s</b><br><br><br><br>Authorised Signatory</td>'
                   "</tr></table>" % (C_BLUE, C_BLUE, ml(doc["bank"]) or "-", decl, e(s["name"] or "")))
        out.append('<p align="center" style="color:#888;font-size:8pt;">This is a computer generated invoice.</p>')
        out.append("</body></html>")
        return "".join(out)


# ==========================================================================
#  SECTION 5 - BACKEND / BUSINESS LOGIC LAYER
# ==========================================================================

DEFAULT_SETTINGS = {
    "trade_name": "Your Trade Name",
    "address": "Shop No., Street, Area\nCity, State - PIN",
    "gst_no": "",
    "phone": "",
    "email": "",
    "invoice_prefix": "INV",
    "default_gst": "3",
    "round_off": "1",
    "bank_details": "Bank Name:\nAccount Name:\nAccount No.:\nIFSC:\nBranch:",
    "declaration": ("We declare that this invoice shows the actual price of the goods described "
                    "and that all particulars are true and correct."),
    "logo_b64": "",
    "setup_done": "0",
    # --- v2: GST / e-invoice / communication
    "seller_city": "",
    "seller_pincode": "",
    "seller_state_code": "",
    "default_hsn": "7117",
    "item_code_prefix": "IT",
    "shipping_sac": "996511",
    "unit": "NOS",
    "country_code": "91",
    "ewb_threshold": "50000",
    "terms": "Goods once sold will not be taken back or exchanged.\nSubject to local jurisdiction.",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_security": "STARTTLS",
    "smtp_user": "",
    "smtp_from_name": "",
    "smtp_remember": "0",
    "smtp_password": "",
    "email_subject": "Invoice {invoice_no} from {seller}",
    "email_body": ("Dear {customer},\n\nPlease find attached invoice {invoice_no} dated {date} for "
                   "Rs. {amount}.\n\nThank you for your business.\n\n{seller}\n{phone}"),
    "wa_message": ("Dear {customer}, your invoice {invoice_no} dated {date} for Rs. {amount} is ready. "
                   "Thank you for shopping with {seller}."),
}

PAYMENT_MODES = ("Cash", "UPI", "Bank transfer", "Card", "Cheque", "Other")


class BillingService:
    """All business rules. The UI calls this class only; this class alone calls Database."""

    def __init__(self, paths, db=None):
        self.paths = paths
        self.db = db or Database(paths.db_path)

    # ---- settings -------------------------------------------------------
    def get_settings(self):
        s = dict(DEFAULT_SETTINGS)
        s.update({k: v for k, v in self.db.settings_all().items() if k in DEFAULT_SETTINGS})
        return s

    def save_settings(self, new):
        errs = []
        if not (new.get("trade_name") or "").strip():
            errs.append("Trade name is required.")
        gst = (new.get("gst_no") or "").strip().upper()
        if gst and not GST_RE.match(gst):
            errs.append("Seller GST number is not a valid 15-character GSTIN.")
        if not is_number(new.get("default_gst", "0")) or not (0 <= D(new.get("default_gst")) <= 100):
            errs.append("Default GST % must be between 0 and 100.")
        if not re.match(r"^[A-Za-z0-9]{1,3}$", new.get("invoice_prefix", "")):
            errs.append("Invoice prefix: 1-3 letters/digits only (GST invoice numbers may have at most "
                        "16 characters, e.g. INV/2026-27/0001).")
        pin = (new.get("seller_pincode") or "").strip()
        if pin and not PIN_RE.match(pin):
            errs.append("Seller PIN code must be 6 digits.")
        sc = (new.get("seller_state_code") or "").strip()
        if sc and sc not in INDIAN_STATES:
            errs.append("Seller state is not valid.")
        hsn = (new.get("default_hsn") or "").strip()
        if hsn and not HSN_RE.match(hsn):
            errs.append("Default HSN must be 4 to 8 digits.")
        em = (new.get("email") or "").strip()
        if em and not EMAIL_RE.match(em):
            errs.append("Seller e-mail address is not valid.")
        if new.get("smtp_port") and not str(new.get("smtp_port")).strip().isdigit():
            errs.append("SMTP port must be a number.")
        if (new.get("item_code_prefix") or "") and not re.match(r"^[A-Za-z0-9]{1,6}$", new["item_code_prefix"]):
            errs.append("Item code prefix: 1-6 letters/digits.")
        if new.get("ewb_threshold") and not is_number(new["ewb_threshold"]):
            errs.append("E-way bill threshold must be a number.")
        if errs:
            raise ValidationError(errs)
        clean = {k: (new[k] if isinstance(new[k], str) else str(new[k])) for k in new if k in DEFAULT_SETTINGS}
        clean["gst_no"] = gst
        if not clean.get("seller_state_code") and state_from_gstin(gst):
            clean["seller_state_code"] = state_from_gstin(gst)
        if clean.get("smtp_remember") != "1":
            clean["smtp_password"] = ""
        clean["trade_name"] = clean["trade_name"].strip()
        clean["setup_done"] = "1"
        self.db.settings_set_many(clean)

    def logo_bytes(self):
        b64 = self.get_settings().get("logo_b64") or ""
        try:
            return base64.b64decode(b64) if b64 else None
        except (ValueError, TypeError):
            return None

    # ---- item master -------------------------------------------------------
    def list_item_names(self):
        return self.db.item_names()

    def list_items(self):
        return self.db.items_list()

    def get_item_by_code(self, code):
        return self.db.item_by_code((code or "").strip())

    def get_item_defaults(self, name):
        return self.db.item_get((name or "").strip())

    def get_item_rates(self, name):
        """Rates used before for this item, ascending, as display strings (may be empty)."""
        d = self.get_item_defaults(name)
        if not d or not d.get("rate_list"):
            return []
        return [x.strip() for x in d["rate_list"].split(",") if x.strip()]

    def save_items(self, rows):
        """rows: (name, default_rate, default_gst[, rate_list[, code[, hsn]]]). Short tuples keep the stored
        rate list / code / HSN of an existing item. Blank names are dropped, duplicates ignored."""
        out, errs, seen_codes = [], [], set()
        seen_names = set()
        for i, row in enumerate(rows, 1):
            name, rate, gst = (row[0] or "").strip(), row[1], row[2]
            if not name:
                continue
            if name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            if rate and not is_number(rate):
                errs.append("Row %d: default rate must be a number." % i)
                continue
            if gst and (not is_number(gst) or not (0 <= D(gst) <= 100)):
                errs.append("Row %d: default GST %% must be 0-100." % i)
                continue
            if len(row) > 3:
                try:
                    rl = parse_rate_list(row[3])[0] or None
                except ValueError as exc:
                    errs.append("Row %d: rate list has a bad value (%s)." % (i, exc))
                    continue
            else:
                old = self.db.item_get(name)
                rl = old["rate_list"] if old else None
            old = self.db.item_get(name)
            code = (row[4] if len(row) > 4 else (old["code"] if old else "")) or ""
            code = code.strip().upper()
            hsn = ((row[5] if len(row) > 5 else (old["hsn"] if old else "")) or "").strip()
            if code:
                if not re.match(r"^[A-Z0-9-]{1,16}$", code):
                    errs.append("Row %d: item code may contain letters, digits and hyphen only." % i)
                    continue
                if code in seen_codes:
                    errs.append("Row %d: item code %s is used twice." % (i, code))
                    continue
                seen_codes.add(code)
            if hsn and not HSN_RE.match(hsn):
                errs.append("Row %d: HSN must be 4 to 8 digits." % i)
                continue
            out.append((name, float(D(rate)) if rate else None, float(D(gst)) if gst else None, rl,
                        code or None, hsn or None))
        if errs:
            raise ValidationError(errs)
        self.db.items_replace_all(out)
        return len(self.db.item_names())

    def import_items_file(self, path):
        """Import names (and, if the file has a 'Rates Used'/'Rate' column, their rate lists).
        Returns (added, already_present)."""
        rows = read_item_rows_from_file(path)
        pairs = []
        for name, rates in rows:
            try:
                rl = parse_rate_list(rates)[0] if rates else ""
            except ValueError:
                rl = ""
            pairs.append((name, rl))
        added, _updated = self.db.items_upsert_rates(pairs)
        return added, len(rows) - added

    # ---- customers ---------------------------------------------------------------
    def customer_names(self):
        return self.db.customer_names()

    def customer_lookup(self, name):
        return self.db.master_latest((name or "").strip())

    def master_customers(self, text=""):
        return self.db.master_list(text)

    def get_master_customer(self, master_id):
        return self.db.master_get(master_id)

    def save_master_customer(self, rec, master_id=None):
        errs = self._customer_errors(self.normalise_customer(rec), need_name=True)
        if errs:
            raise ValidationError(errs)
        rec = self.normalise_customer(rec)
        if self.db.master_exists(rec["name"], rec["gst"], rec["mobile"], master_id):
            raise ValidationError(["A customer with the same name, GSTIN and mobile already exists."])
        return self.db.master_save(rec, master_id)

    def delete_master_customer(self, master_id):
        return self.db.master_delete(master_id)

    def customer_balance(self, name, gst="", master_id=None):
        for r in self.db.master_list(name):
            if master_id is not None:
                if r["id"] == master_id:
                    return r["billed"] - r["paid"]
            elif r["name"].lower() == (name or "").strip().lower() and r["gst_no"] == (gst or ""):
                return r["billed"] - r["paid"]
        return 0.0

    # ---- numbering -----------------------------------------------------------------
    def next_invoice_no(self, on_date=None):
        on_date = on_date or date.today()
        prefix = "%s/%s/" % (self.get_settings()["invoice_prefix"], financial_year(on_date))
        seq = 0
        for no in self.db.invoice_numbers_like(prefix):
            tail = no[len(prefix):] if no.startswith(prefix) else ""
            if tail.isdigit():
                seq = max(seq, int(tail))
        return "%s%04d" % (prefix, seq + 1)

    # ---- calculations -----------------------------------------------------------------
    @staticmethod
    def calc_line(qty, rate, gst, disc=0):
        """amount = qty x rate; discount % comes off the amount; GST is charged on the taxable value."""
        qty, rate, gst, disc = D(qty), D(rate), D(gst), D(disc)
        amount = q2(qty * rate)
        disc_amt = q2(amount * disc / Decimal(100))
        taxable = amount - disc_amt
        gst_amount = q2(taxable * gst / Decimal(100))
        return {"amount": amount, "disc_pct": disc, "disc_amt": disc_amt, "taxable": taxable,
                "gst_amount": gst_amount, "total": taxable + gst_amount}

    @staticmethod
    def line_is_blank(l):
        return not (str(l.get("name", "")).strip() or str(l.get("qty", "")).strip() or str(l.get("rate", "")).strip())

    def seller_state(self, settings=None):
        s = settings or self.get_settings()
        return s.get("seller_state_code") or state_from_gstin(s.get("gst_no", ""))

    def is_igst_for(self, place_of_supply, settings=None):
        """Inter-state supply (IGST) when the place of supply differs from the seller's state."""
        seller = self.seller_state(settings)
        return bool(place_of_supply and seller and place_of_supply != seller)

    def calculate(self, lines, is_igst=False, round_off=None, shipping=None, shipping_gst=None, settings=None):
        """Lenient totals used for live display/preview (bad cells count as 0).
        Tax rows are grouped by (HSN, GST %). Shipping is a separate service charge (SAC) with its own GST %."""
        s = settings or self.get_settings()
        if round_off is None:
            round_off = s["round_off"] == "1"
        default_hsn = s.get("default_hsn", "")
        cache = {}
        calc, groups = [], {}
        for l in lines:
            if self.line_is_blank(l):
                continue
            name = str(l.get("name", "")).strip()
            if name not in cache:
                cache[name] = self.db.item_get(name) or {}
            master = cache[name]
            r = self.calc_line(l.get("qty"), l.get("rate"), l.get("gst"), l.get("disc"))
            gst = D(l.get("gst"))
            hsn = (str(l.get("hsn", "")).strip() or master.get("hsn") or default_hsn or "")
            code = (str(l.get("code", "")).strip() or master.get("code") or "")
            row = {"sl": len(calc) + 1, "name": name, "code": code, "hsn": hsn, "qty": D(l.get("qty")),
                   "rate": q2(D(l.get("rate"))), "gst": gst, **r}
            calc.append(row)
            g = groups.setdefault((hsn, gst), {"taxable": Decimal(0), "tax": Decimal(0)})
            g["taxable"] += r["taxable"]
            g["tax"] += r["gst_amount"]
        items_gross = sum((r["amount"] for r in calc), Decimal(0))
        discount_total = sum((r["disc_amt"] for r in calc), Decimal(0))
        items_subtotal = items_gross - discount_total          # taxable value of the goods
        ship_amt = max(q2(D(shipping)), Decimal(0))
        ship_rate = D(shipping_gst)
        ship_gst_amt = q2(ship_amt * ship_rate / Decimal(100)) if ship_amt else Decimal(0)
        if ship_amt:
            g = groups.setdefault((s.get("shipping_sac", ""), ship_rate), {"taxable": Decimal(0), "tax": Decimal(0)})
            g["taxable"] += ship_amt
            g["tax"] += ship_gst_amt
        subtotal = items_subtotal + ship_amt            # taxable value of the whole invoice
        total_gst = sum((r["gst_amount"] for r in calc), Decimal(0)) + ship_gst_amt
        pre = subtotal + total_gst
        grand = pre.quantize(Decimal(1), rounding=ROUND_HALF_UP) if round_off else pre
        tax_rows = []
        for (hsn, gst) in sorted(groups, key=lambda k: (k[0], k[1])):
            g = groups[(hsn, gst)]
            tax = q2(g["tax"])
            if is_igst:
                cgst = sgst = Decimal(0)
                igst = tax
            else:
                cgst = q2(tax / 2)
                sgst = tax - cgst
                igst = Decimal(0)
            tax_rows.append({"hsn": hsn, "gst": gst, "taxable": q2(g["taxable"]), "cgst": cgst, "sgst": sgst,
                             "igst": igst, "tax": tax})
        return {"lines": calc, "tax_rows": tax_rows, "items_gross": q2(items_gross),
                "discount_total": q2(discount_total), "items_subtotal": q2(items_subtotal),
                "shipping": ship_amt, "shipping_gst": ship_rate if ship_amt else Decimal(0),
                "shipping_gst_amount": ship_gst_amt, "shipping_sac": s.get("shipping_sac", ""),
                "subtotal": q2(subtotal), "total_gst": q2(total_gst),
                "total_cgst": sum((t["cgst"] for t in tax_rows), Decimal(0)),
                "total_sgst": sum((t["sgst"] for t in tax_rows), Decimal(0)),
                "total_igst": sum((t["igst"] for t in tax_rows), Decimal(0)),
                "round_off": q2(grand - pre), "grand_total": q2(grand), "words": amount_in_words(grand)}

    # ---- validation ---------------------------------------------------------------------
    @staticmethod
    def normalise_customer(c):
        return {"name": " ".join((c.get("name") or "").split()),
                "address": (c.get("address") or "").strip(),
                "mobile": (c.get("mobile") or "").strip(),
                "gst": (c.get("gst") or c.get("gst_no") or "").strip().upper().replace(" ", ""),
                "email": (c.get("email") or "").strip(),
                "city": (c.get("city") or "").strip(),
                "state_code": (c.get("state_code") or "").strip(),
                "pincode": (c.get("pincode") or "").strip()}

    @staticmethod
    def _customer_errors(c, need_name=True):
        errs = []
        if need_name and not c["name"]:
            errs.append("Customer name is required.")
        elif len(c["name"]) > 120:
            errs.append("Customer name is too long (max 120 characters).")
        if c["mobile"]:
            digits = re.sub(r"\D", "", c["mobile"])
            if digits.startswith("91") and len(digits) == 12:
                digits = digits[2:]
            if digits.startswith("0") and len(digits) == 11:
                digits = digits[1:]
            if len(digits) != 10:
                errs.append("Mobile number must have 10 digits.")
        if c["gst"] and not GST_RE.match(c["gst"]):
            errs.append("Customer GST number is not a valid 15-character GSTIN (leave blank if none).")
        if c["email"] and not EMAIL_RE.match(c["email"]):
            errs.append("Customer e-mail address is not valid.")
        if c["pincode"] and not PIN_RE.match(c["pincode"]):
            errs.append("Customer PIN code must be 6 digits.")
        if c["state_code"] and c["state_code"] not in INDIAN_STATES:
            errs.append("Customer state is not valid.")
        return errs

    def validate_invoice(self, data):
        errs = self._customer_errors(self.normalise_customer(data.get("customer", {})))
        pos = (data.get("place_of_supply") or "").strip()
        if pos and pos not in INDIAN_STATES:
            errs.append("Place of supply is not a valid state.")
        try:
            datetime.strptime(data.get("invoice_date", ""), "%Y-%m-%d")
        except ValueError:
            errs.append("Invoice date is not valid.")
        lines = [l for l in data.get("lines", []) if not self.line_is_blank(l)]
        if not lines:
            errs.append("Add at least one item.")
        ship = str(data.get("shipping", "")).strip()
        if ship and (not is_number(ship) or D(ship) < 0):
            errs.append("Shipping charges must be 0 or more.")
        sg = str(data.get("shipping_gst", "")).strip()
        if sg and (not is_number(sg) or not (0 <= D(sg) <= 100)):
            errs.append("Shipping GST % must be between 0 and 100.")
        for idx, l in enumerate(data.get("lines", []), 1):
            if self.line_is_blank(l):
                continue
            tag = "Row %d: " % idx
            if not str(l.get("name", "")).strip():
                errs.append(tag + "item name is required.")
            if not is_number(l.get("qty")) or D(l.get("qty")) <= 0:
                errs.append(tag + "quantity must be greater than 0.")
            if not is_number(l.get("rate")) or D(l.get("rate")) < 0:
                errs.append(tag + "rate must be 0 or more.")
            g = l.get("gst")
            if str(g).strip() != "" and (not is_number(g) or not (0 <= D(g) <= 100)):
                errs.append(tag + "GST % must be between 0 and 100.")
            d = l.get("disc")
            if str(d or "").strip() != "" and (not is_number(d) or not (0 <= D(d) <= 100)):
                errs.append(tag + "discount % must be between 0 and 100.")
            h = str(l.get("hsn", "")).strip()
            if h and not HSN_RE.match(h):
                errs.append(tag + "HSN must be 4 to 8 digits.")
        return errs

    # ---- document model (shared by preview / PDF / print) -----------------------------------
    def build_doc(self, data, invoice_no=None, invoice_id=None):
        s = self.get_settings()
        igst = bool(data.get("is_igst"))
        res = self.calculate(data.get("lines", []), igst, shipping=data.get("shipping"),
                             shipping_gst=data.get("shipping_gst"), settings=s)
        pos = (data.get("place_of_supply") or "").strip()
        cust = self.normalise_customer(data.get("customer", {}))
        sstate = self.seller_state(s)
        einv = self.db.einvoice_get(invoice_id) if invoice_id else None
        ewb = self.db.eway_get(invoice_id) if invoice_id else None
        paid = self.db.paid_total(invoice_id) if invoice_id else 0
        return {
            "seller": {"name": s["trade_name"], "address": s["address"], "gst_no": s["gst_no"],
                       "phone": s["phone"], "email": s["email"], "logo_bytes": self.logo_bytes(),
                       "city": s["seller_city"], "pincode": s["seller_pincode"], "state_code": sstate,
                       "state": INDIAN_STATES.get(sstate, "")},
            "invoice_no": invoice_no or data.get("invoice_no", ""),
            "date_display": iso_to_display(data.get("invoice_date", "")),
            "customer": cust,
            "customer_state": INDIAN_STATES.get(cust["state_code"], ""),
            "place_of_supply": pos, "place_of_supply_name": INDIAN_STATES.get(pos, ""),
            "is_igst": igst,
            "lines": res["lines"], "tax_rows": res["tax_rows"], "subtotal": res["subtotal"],
            "items_gross": res["items_gross"], "discount_total": res["discount_total"],
            "items_subtotal": res["items_subtotal"], "shipping": res["shipping"],
            "shipping_gst": res["shipping_gst"], "shipping_gst_amount": res["shipping_gst_amount"],
            "shipping_sac": res["shipping_sac"],
            "total_cgst": res["total_cgst"], "total_sgst": res["total_sgst"], "total_igst": res["total_igst"],
            "total_gst": res["total_gst"], "round_off": res["round_off"], "grand_total": res["grand_total"],
            "words": res["words"], "bank": s["bank_details"], "declaration": s["declaration"],
            "terms": s["terms"], "notes": (data.get("notes") or "").strip(),
            "einvoice": einv if einv and einv.get("irn") else None,
            "eway": ewb if ewb and ewb.get("ewb_no") else None,
            "paid": q2(D(paid)), "balance": q2(res["grand_total"] - D(paid)) if invoice_id else None,
        }

    # ---- invoice CRUD -----------------------------------------------------------------------------
    def _guard_locked(self, invoice_id, action):
        e = self.db.einvoice_get(invoice_id)
        if e and e.get("irn"):
            raise ValidationError(["This invoice has an IRN (e-invoice) recorded, so it cannot be %s. "
                                   "Cancel the IRN on the GST portal first, then use E-Invoice > Clear record." % action])

    def save_invoice(self, data, invoice_id=None):
        errs = self.validate_invoice(data)
        if errs:
            raise ValidationError(errs)
        if invoice_id is not None:
            self._guard_locked(invoice_id, "edited")
        s = self.get_settings()
        cust = self.normalise_customer(data["customer"])
        pos = (data.get("place_of_supply") or "").strip()
        res = self.calculate(data["lines"], bool(data.get("is_igst")),
                             shipping=data.get("shipping"), shipping_gst=data.get("shipping_gst"), settings=s)
        invoice_no = data.get("invoice_no", "").strip()
        if invoice_id is None:
            on_date = datetime.strptime(data["invoice_date"], "%Y-%m-%d").date()
            if not invoice_no or self.db.invoice_no_exists(invoice_no):
                invoice_no = self.next_invoice_no(on_date)
        else:
            existing = self.db.invoice_get(invoice_id)
            if not existing:
                raise ValidationError(["This invoice no longer exists (it may have been deleted or restored over)."])
            invoice_no = existing["header"]["invoice_no"]
        header = {"invoice_no": invoice_no, "invoice_date": data["invoice_date"],
                  "is_igst": bool(data.get("is_igst")), "subtotal": float(res["items_subtotal"]),
                  "shipping_amount": float(res["shipping"]), "shipping_gst": float(res["shipping_gst"]),
                  "total_gst": float(res["total_gst"]), "round_off": float(res["round_off"]),
                  "grand_total": float(res["grand_total"]), "place_of_supply": pos,
                  "discount_total": float(res["discount_total"]), "notes": (data.get("notes") or "").strip()}
        lines = [{"name": r["name"], "code": r["code"], "hsn": r["hsn"], "qty": float(r["qty"]),
                  "rate": float(r["rate"]), "gst": float(r["gst"]), "amount": float(r["amount"]),
                  "disc_pct": float(r["disc_pct"]), "disc_amt": float(r["disc_amt"]),
                  "taxable": float(r["taxable"]), "gst_amount": float(r["gst_amount"]),
                  "total": float(r["total"])} for r in res["lines"]]
        taxes = [{k: (v if k == "hsn" else float(v)) for k, v in t.items()} for t in res["tax_rows"]]
        new_id = self.db.invoice_save(invoice_id, header, cust, lines, taxes)
        self.db.items_add_names([l["name"] for l in lines])     # new item names join the dropdown list
        return new_id, invoice_no

    def load_invoice(self, invoice_id):
        rec = self.db.invoice_get(invoice_id)
        if not rec:
            return None
        h = rec["header"]
        return {
            "id": h["id"], "invoice_no": h["invoice_no"], "invoice_date": h["invoice_date"],
            "is_igst": bool(h["is_igst"]), "place_of_supply": h.get("place_of_supply") or "",
            "notes": h.get("notes") or "",
            "shipping": fmt_num(D("%.2f" % (h["shipping_amount"] or 0)), 2) if h["shipping_amount"] else "",
            "shipping_gst": fmt_num(h["shipping_gst"] or 0, 2),
            "customer": {"name": h["c_name"], "address": h["c_address"], "mobile": h["c_mobile"], "gst": h["c_gst"],
                         "email": h.get("c_email") or "", "city": h.get("c_city") or "",
                         "state_code": h.get("c_state") or "", "pincode": h.get("c_pincode") or ""},
            "lines": [{"name": l["item_name"], "code": l.get("item_code") or "", "hsn": l.get("hsn") or "",
                       "qty": fmt_num(l["qty"]), "rate": fmt_num(D("%.2f" % l["rate"]), 2),
                       "disc": fmt_num(l.get("discount_percent") or 0, 2) if l.get("discount_percent") else "",
                       "gst": fmt_num(l["gst_percent"], 2)} for l in rec["lines"]],
        }

    def duplicate_data(self, invoice_id):
        """Data for a NEW invoice copied from an existing one (today's date, no number, no payments / IRN)."""
        d = self.load_invoice(invoice_id)
        if not d:
            return None
        d.pop("id", None)
        d["invoice_no"] = ""
        d["invoice_date"] = date.today().strftime("%Y-%m-%d")
        return d

    def delete_invoice(self, invoice_id):
        self._guard_locked(invoice_id, "deleted")
        return self.db.invoice_delete(invoice_id)

    def search_invoices(self, text="", date_from=None, date_to=None):
        return self.db.invoice_search(text, date_from, date_to)

    def invoice_count(self):
        return self.db.conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]

    # ---- payments ---------------------------------------------------------------------------
    @staticmethod
    def payment_status(total, paid):
        total, paid = q2(D(total)), q2(D(paid))
        if paid >= total - Decimal("0.005"):
            return "Paid"
        return "Partly paid" if paid > 0 else "Unpaid"

    def invoice_payment_info(self, invoice_id):
        h = self.db.invoice_get(invoice_id)
        if not h:
            return None
        total = D("%.2f" % h["header"]["grand_total"])
        paid = D("%.2f" % self.db.paid_total(invoice_id))
        return {"total": total, "paid": paid, "balance": total - paid, "status": self.payment_status(total, paid),
                "invoice_no": h["header"]["invoice_no"]}

    def add_payment(self, invoice_id, pay_date, amount, mode="Cash", reference="", notes=""):
        info = self.invoice_payment_info(invoice_id)
        errs = []
        if not info:
            raise ValidationError(["This invoice no longer exists."])
        try:
            datetime.strptime(pay_date, "%Y-%m-%d")
        except (ValueError, TypeError):
            errs.append("Payment date is not valid.")
        if not is_number(amount) or D(amount) <= 0:
            errs.append("Payment amount must be greater than 0.")
        elif q2(D(amount)) > info["balance"] + Decimal("0.005"):
            errs.append("Amount is more than the balance due (%s)." % fmt_money(info["balance"]))
        if mode not in PAYMENT_MODES:
            errs.append("Choose a payment mode.")
        if errs:
            raise ValidationError(errs)
        return self.db.payment_add(invoice_id, pay_date, float(q2(D(amount))), mode, reference.strip(), notes.strip())

    def delete_payment(self, payment_id):
        return self.db.payment_delete(payment_id)

    def list_payments(self, invoice_id):
        return self.db.payments_for(invoice_id)

    def search_payments(self, text="", date_from=None, date_to=None):
        return self.db.payments_all(text, date_from, date_to)

    # ---- e-invoice (IRN) ----------------------------------------------------------------------
    @staticmethod
    def _addr_parts(address, city):
        lines = [x.strip() for x in (address or "").replace("\r", "").split("\n") if x.strip()]
        a1 = (lines[0] if lines else "")[:100]
        a2 = (", ".join(lines[1:]))[:100]
        return a1, a2, (city or "").strip()

    def _invoice_context(self, invoice_id):
        data = self.load_invoice(invoice_id)
        if not data:
            raise ValidationError(["Invoice not found."])
        s = self.get_settings()
        doc = self.build_doc(data, invoice_id=invoice_id)
        return data, s, doc

    def einvoice_readiness(self, invoice_id):
        """List of problems that would make the IRP reject this invoice (empty list = ready)."""
        data, s, doc = self._invoice_context(invoice_id)
        errs = []
        c = doc["customer"]
        if not s["gst_no"]:
            errs.append("Your own GSTIN is missing (Settings).")
        if not doc["seller"]["state_code"]:
            errs.append("Your state is missing (Settings).")
        if not s["seller_pincode"]:
            errs.append("Your PIN code is missing (Settings).")
        if not s["seller_city"]:
            errs.append("Your city / location is missing (Settings).")
        if not c["gst"]:
            errs.append("E-invoice is for B2B sales: the customer needs a GSTIN.")
        if not c["pincode"]:
            errs.append("Customer PIN code is missing.")
        if not c["state_code"]:
            errs.append("Customer state is missing.")
        if not c["city"]:
            errs.append("Customer city / location is missing (minimum 3 characters).")
        elif len(c["city"]) < 3:
            errs.append("Customer city must be at least 3 characters.")
        if not c["address"]:
            errs.append("Customer address is missing.")
        if not doc["place_of_supply"]:
            errs.append("Place of supply is missing.")
        if len(doc["invoice_no"]) > 16:
            errs.append("Invoice number is longer than 16 characters (shorten the prefix in Settings).")
        if c["gst"] and doc["seller"]["gst_no"] and c["gst"] == doc["seller"]["gst_no"]:
            errs.append("Seller and buyer GSTIN are the same.")
        for l in doc["lines"]:
            if not l["hsn"]:
                errs.append("Item '%s' has no HSN." % l["name"])
        if not doc["lines"]:
            errs.append("The invoice has no items.")
        return errs

    def einvoice_payload(self, invoice_id):
        """One invoice as an IRP e-invoice (schema 1.1) dictionary."""
        data, s, doc = self._invoice_context(invoice_id)
        errs = self.einvoice_readiness(invoice_id)
        if errs:
            raise ValidationError(errs)
        sel = doc["seller"]
        c = doc["customer"]
        igst = doc["is_igst"]
        s1, s2, sloc = self._addr_parts(sel["address"], sel["city"])
        b1, b2, bloc = self._addr_parts(c["address"], c["city"])

        def n(v, places=2):
            return float(q2(D(v))) if places == 2 else float(D(v).quantize(Decimal(1).scaleb(-places)))
        items = []
        for l in doc["lines"]:
            rate = l["gst"]
            tax = l["gst_amount"]
            cg = sg = ig = Decimal(0)
            if igst:
                ig = tax
            else:
                cg = q2(tax / 2)
                sg = tax - cg
            items.append({"SlNo": str(len(items) + 1), "PrdDesc": l["name"][:300], "IsServc": "N",
                          "HsnCd": l["hsn"], "Qty": float(l["qty"]), "Unit": s["unit"] or "NOS",
                          "UnitPrice": n(l["rate"], 3), "TotAmt": n(l["amount"]), "Discount": n(l["disc_amt"]),
                          "AssAmt": n(l["taxable"]), "GstRt": float(rate), "IgstAmt": n(ig), "CgstAmt": n(cg),
                          "SgstAmt": n(sg), "CesRt": 0, "CesAmt": 0, "TotItemVal": n(l["total"])})
        if doc["shipping"] > 0:
            tax = doc["shipping_gst_amount"]
            cg = sg = ig = Decimal(0)
            if igst:
                ig = tax
            else:
                cg = q2(tax / 2)
                sg = tax - cg
            items.append({"SlNo": str(len(items) + 1), "PrdDesc": "Shipping charges", "IsServc": "Y",
                          "HsnCd": s["shipping_sac"] or "996511", "Qty": 1, "Unit": "OTH",
                          "UnitPrice": n(doc["shipping"], 3), "TotAmt": n(doc["shipping"]), "Discount": 0,
                          "AssAmt": n(doc["shipping"]), "GstRt": float(doc["shipping_gst"]), "IgstAmt": n(ig),
                          "CgstAmt": n(cg), "SgstAmt": n(sg), "CesRt": 0, "CesAmt": 0,
                          "TotItemVal": n(doc["shipping"] + tax)})
        seller = {"Gstin": sel["gst_no"], "LglNm": sel["name"][:100], "TrdNm": sel["name"][:100],
                  "Addr1": s1 or sel["name"][:100], "Loc": sloc, "Pin": int(sel["pincode"]),
                  "Stcd": sel["state_code"]}
        if s2:
            seller["Addr2"] = s2
        ph = re.sub(r"\D", "", sel["phone"] or "")
        if 6 <= len(ph) <= 12:
            seller["Ph"] = int(ph)
        if sel["email"] and EMAIL_RE.match(sel["email"]):
            seller["Em"] = sel["email"]
        buyer = {"Gstin": c["gst"], "LglNm": c["name"][:100], "Pos": doc["place_of_supply"],
                 "Addr1": b1, "Loc": bloc, "Pin": int(c["pincode"]), "Stcd": c["state_code"]}
        if b2:
            buyer["Addr2"] = b2
        mob = mobile_digits(c["mobile"], "")[-10:] if c["mobile"] else ""
        if len(mob) == 10:
            buyer["Ph"] = int(mob)
        if c["email"]:
            buyer["Em"] = c["email"]
        return {
            "Version": "1.1",
            "TranDtls": {"TaxSch": "GST", "SupTyp": "B2B", "RegRev": "N", "IgstOnIntra": "N"},
            "DocDtls": {"Typ": "INV", "No": doc["invoice_no"],
                        "Dt": datetime.strptime(data["invoice_date"], "%Y-%m-%d").strftime("%d/%m/%Y")},
            "SellerDtls": seller, "BuyerDtls": buyer, "ItemList": items,
            "ValDtls": {"AssVal": n(doc["subtotal"]), "CgstVal": n(doc["total_cgst"]),
                        "SgstVal": n(doc["total_sgst"]), "IgstVal": n(doc["total_igst"]), "CesVal": 0,
                        "Disc": 0, "OthChrg": 0, "RndOffAmt": n(doc["round_off"]),
                        "TotInvVal": n(doc["grand_total"])},
        }

    def export_einvoice_json(self, invoice_ids, dest=None):
        """Write one JSON file (a list of invoices) ready for the IRP 'Bulk Generation' upload."""
        if not invoice_ids:
            raise ValidationError(["Select at least one invoice."])
        payloads, problems = [], []
        for iid in invoice_ids:
            try:
                payloads.append(self.einvoice_payload(iid))
            except ValidationError as exc:
                h = self.db.invoice_get(iid)
                no = h["header"]["invoice_no"] if h else str(iid)
                problems.extend("%s: %s" % (no, m) for m in exc.messages)
        if problems:
            raise ValidationError(problems)
        dest = dest or os.path.join(self.paths.export_dir, "einvoice_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(payloads, f, indent=2, ensure_ascii=False)
        return dest

    def save_einvoice(self, invoice_id, irn, ack_no, ack_date, signed_qr=""):
        irn = (irn or "").strip().lower()
        if not re.match(r"^[0-9a-f]{64}$", irn):
            raise ValidationError(["IRN must be the 64-character code (letters a-f and digits) shown by the portal."])
        if not self.db.invoice_get(invoice_id):
            raise ValidationError(["Invoice not found."])
        self.db.einvoice_set(invoice_id, irn, (ack_no or "").strip(), (ack_date or "").strip(), (signed_qr or "").strip())

    def clear_einvoice(self, invoice_id):
        self.db.einvoice_clear(invoice_id)

    def get_einvoice(self, invoice_id):
        return self.db.einvoice_get(invoice_id)

    # ---- e-way bill -----------------------------------------------------------------------------
    def eway_needed(self, invoice_id):
        h = self.db.invoice_get(invoice_id)
        if not h:
            return False
        return D("%.2f" % h["header"]["grand_total"]) >= D(self.get_settings().get("ewb_threshold") or 50000)

    def eway_readiness(self, invoice_id):
        data, s, doc = self._invoice_context(invoice_id)
        errs = []
        c = doc["customer"]
        if not s["gst_no"]:
            errs.append("Your own GSTIN is missing (Settings).")
        for lab, v in (("Your PIN code", s["seller_pincode"]), ("Your city", s["seller_city"]),
                       ("Your state", doc["seller"]["state_code"]), ("Customer PIN code", c["pincode"]),
                       ("Customer state", c["state_code"]), ("Customer city", c["city"])):
            if not v:
                errs.append("%s is missing." % lab)
        if not doc["lines"]:
            errs.append("The invoice has no items.")
        for l in doc["lines"]:
            if not l["hsn"]:
                errs.append("Item '%s' has no HSN." % l["name"])
        ew = self.db.eway_get(invoice_id) or {}
        if not ew.get("distance"):
            errs.append("Approximate distance (km) is missing - enter it in the transport details.")
        if ew.get("trans_mode", "1") == "1" and not (ew.get("vehicle_no") or ew.get("transporter_id")):
            errs.append("For road transport give a vehicle number or the transporter's GSTIN.")
        return errs

    def save_eway_details(self, invoice_id, rec):
        errs = []
        dist = str(rec.get("distance", "")).strip()
        if dist and (not dist.isdigit() or int(dist) > 4000):
            errs.append("Distance must be a whole number of km (0-4000).")
        veh = re.sub(r"[\s-]", "", (rec.get("vehicle_no") or "").upper())
        if veh and not re.match(r"^[A-Z0-9]{6,12}$", veh):
            errs.append("Vehicle number looks wrong (e.g. MH12AB1234).")
        tid = (rec.get("transporter_id") or "").strip().upper()
        if tid and not GST_RE.match(tid):
            errs.append("Transporter ID must be a valid 15-character GSTIN.")
        ewb = (rec.get("ewb_no") or "").strip()
        if ewb and not re.match(r"^\d{12}$", ewb):
            errs.append("E-way bill number must be 12 digits.")
        if rec.get("trans_mode", "1") not in ("1", "2", "3", "4"):
            errs.append("Transport mode is not valid.")
        if errs:
            raise ValidationError(errs)
        clean = dict(rec)
        clean.update({"distance": int(dist) if dist else 0, "vehicle_no": veh, "transporter_id": tid,
                      "ewb_no": ewb})
        self.db.eway_set(invoice_id, clean)

    def get_eway(self, invoice_id):
        return self.db.eway_get(invoice_id)

    def clear_eway(self, invoice_id):
        self.db.eway_clear(invoice_id)

    def eway_payload_row(self, invoice_id):
        data, s, doc = self._invoice_context(invoice_id)
        errs = self.eway_readiness(invoice_id)
        if errs:
            raise ValidationError(errs)
        ew = self.db.eway_get(invoice_id) or {}
        sel, c = doc["seller"], doc["customer"]
        s1, s2, sloc = self._addr_parts(sel["address"], sel["city"])
        b1, b2, bloc = self._addr_parts(c["address"], c["city"])
        igst = doc["is_igst"]
        items = []
        for l in doc["lines"]:
            items.append({"productName": l["name"][:100], "productDesc": l["name"][:100], "hsnCode": int(l["hsn"]),
                          "quantity": float(l["qty"]), "qtyUnit": s["unit"] or "NOS",
                          "taxableAmount": float(l["taxable"]),
                          "cgstRate": float(l["gst"] / 2) if not igst else 0,
                          "sgstRate": float(l["gst"] / 2) if not igst else 0,
                          "igstRate": float(l["gst"]) if igst else 0, "cessRate": 0})
        items_taxable = doc["items_subtotal"]
        other = doc["shipping"] + doc["round_off"]
        row = {
            "userGstin": sel["gst_no"], "supplyType": "O", "subSupplyType": 1, "subSupplyDesc": "",
            "docType": "INV", "docNo": doc["invoice_no"],
            "docDate": datetime.strptime(data["invoice_date"], "%Y-%m-%d").strftime("%d/%m/%Y"),
            "transType": 1,
            "fromGstin": sel["gst_no"], "fromTrdName": sel["name"][:100], "fromAddr1": s1, "fromAddr2": s2,
            "fromPlace": sloc, "fromPincode": int(sel["pincode"]), "fromStateCode": int(sel["state_code"]),
            "actFromStateCode": int(sel["state_code"]),
            "toGstin": c["gst"] or "URP", "toTrdName": c["name"][:100], "toAddr1": b1, "toAddr2": b2,
            "toPlace": bloc, "toPincode": int(c["pincode"]), "toStateCode": int(c["state_code"]),
            "actToStateCode": int(doc["place_of_supply"] or c["state_code"]),
            "totalValue": float(items_taxable), "cgstValue": float(doc["total_cgst"]),
            "sgstValue": float(doc["total_sgst"]), "igstValue": float(doc["total_igst"]), "cessValue": 0,
            "OthValue": float(other), "totInvValue": float(doc["grand_total"]),
            "transMode": int(ew.get("trans_mode") or 1), "transDistance": int(ew.get("distance") or 0),
            "transporterName": ew.get("transporter_name") or "", "transporterId": ew.get("transporter_id") or "",
            "transDocNo": ew.get("trans_doc_no") or "", "transDocDate": ew.get("trans_doc_date") or "",
            "vehicleNo": ew.get("vehicle_no") or "", "vehicleType": ew.get("vehicle_type") or "R",
            "itemList": items,
        }
        return row

    def export_eway_json(self, invoice_ids, dest=None):
        if not invoice_ids:
            raise ValidationError(["Select at least one invoice."])
        rows, problems = [], []
        for iid in invoice_ids:
            try:
                rows.append(self.eway_payload_row(iid))
            except ValidationError as exc:
                h = self.db.invoice_get(iid)
                no = h["header"]["invoice_no"] if h else str(iid)
                problems.extend("%s: %s" % (no, m) for m in exc.messages)
        if problems:
            raise ValidationError(problems)
        dest = dest or os.path.join(self.paths.export_dir, "ewaybill_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        with open(dest, "w", encoding="utf-8") as f:
            json.dump({"version": "1.0.0621", "billLists": rows}, f, indent=2, ensure_ascii=False)
        return dest

    # ---- sending: WhatsApp / e-mail -------------------------------------------------------------
    def message_vars(self, invoice_id):
        s = self.get_settings()
        h = self.db.invoice_get(invoice_id)
        if not h:
            raise ValidationError(["Invoice not found."])
        hd = h["header"]
        info = self.invoice_payment_info(invoice_id)
        return {"customer": hd["c_name"], "invoice_no": hd["invoice_no"], "date": iso_to_display(hd["invoice_date"]),
                "amount": fmt_money(D("%.2f" % hd["grand_total"])), "seller": s["trade_name"], "phone": s["phone"],
                "balance": fmt_money(info["balance"]), "status": info["status"]}

    @staticmethod
    def _fill(template, vars_):
        class _D(dict):
            def __missing__(self, k):
                return "{%s}" % k
        try:
            return template.format_map(_D(vars_))
        except (ValueError, IndexError, AttributeError):
            return template

    def whatsapp_link(self, invoice_id):
        """wa.me link that opens a chat with the customer with the message typed in. (WhatsApp links cannot
        attach files - the caller should also reveal the PDF so it can be attached by hand.)"""
        s = self.get_settings()
        hd = self.db.invoice_get(invoice_id)["header"]
        number = mobile_digits(hd["c_mobile"], s["country_code"] or "91")
        if len(number) < 11:
            raise ValidationError(["The customer has no valid mobile number on this invoice."])
        msg = self._fill(s["wa_message"], self.message_vars(invoice_id))
        return "https://wa.me/%s?text=%s" % (number, quote(msg)), msg

    def email_parts(self, invoice_id):
        s = self.get_settings()
        hd = self.db.invoice_get(invoice_id)["header"]
        v = self.message_vars(invoice_id)
        return {"to": hd.get("c_email") or "", "subject": self._fill(s["email_subject"], v),
                "body": self._fill(s["email_body"], v)}

    def mailto_link(self, to, subject, body):
        return "mailto:%s?subject=%s&body=%s" % (quote(to), quote(subject), quote(body))

    def smtp_ready(self):
        s = self.get_settings()
        return bool(s["smtp_host"] and s["smtp_user"])

    def send_email(self, to, subject, body, attachment_path=None, password=None, timeout=30):
        """Blocking SMTP send (call from a worker thread). Raises ValidationError with a friendly message."""
        s = self.get_settings()
        if not EMAIL_RE.match(to or ""):
            raise ValidationError(["The recipient e-mail address is not valid."])
        if not s["smtp_host"] or not s["smtp_user"]:
            raise ValidationError(["E-mail sending is not set up yet (Settings > E-mail)."])
        pwd = password if password is not None else s.get("smtp_password", "")
        if not pwd:
            raise ValidationError(["An e-mail password / app password is needed."])
        msg = EmailMessage()
        sender = s["smtp_user"] if EMAIL_RE.match(s["smtp_user"]) else (s["email"] or s["smtp_user"])
        msg["From"] = ("%s <%s>" % (s["smtp_from_name"], sender)) if s["smtp_from_name"] else sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)
        if attachment_path:
            ctype = mimetypes.guess_type(attachment_path)[0] or "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            with open(attachment_path, "rb") as f:
                msg.add_attachment(f.read(), maintype=maintype, subtype=subtype,
                                   filename=os.path.basename(attachment_path))
        port = int(s["smtp_port"] or 587)
        try:
            ctx = ssl.create_default_context()
            if s["smtp_security"] == "SSL":
                srv = smtplib.SMTP_SSL(s["smtp_host"], port, timeout=timeout, context=ctx)
            else:
                srv = smtplib.SMTP(s["smtp_host"], port, timeout=timeout)
            with srv:
                if s["smtp_security"] == "STARTTLS":
                    srv.starttls(context=ctx)
                srv.login(s["smtp_user"], pwd)
                srv.send_message(msg)
        except smtplib.SMTPAuthenticationError:
            raise ValidationError(["The mail server rejected the user name / password. Gmail and most providers "
                                   "need an 'app password', not your normal password."])
        except (smtplib.SMTPException, OSError) as exc:
            raise ValidationError(["Could not send the e-mail: %s" % exc])

    # ---- reports ------------------------------------------------------------------------------------
    REPORTS = (("daily", "Daily sales"), ("monthly", "Monthly sales"), ("gst_rate", "GST summary (rate-wise)"),
               ("hsn", "HSN-wise summary"), ("b2b_b2c", "B2B / B2C split"), ("customer", "Customer-wise sales"),
               ("item", "Item-wise sales"), ("receivable", "Outstanding payments"))

    def report(self, kind, date_from, date_to):
        """-> (headers, rows (list of lists of display strings), totals row or None). Money in Indian format."""
        raw = self.db.report_rows(kind, date_from, date_to)
        m = lambda v: fmt_money(D("%.2f" % (v or 0)))
        if kind in ("daily", "monthly"):
            head = ["Date" if kind == "daily" else "Month", "Invoices", "Taxable value", "GST", "Discount", "Total"]
            rows = [[iso_to_display(r["period"]) if kind == "daily" else r["period"], str(r["invoices"]),
                     m(r["taxable"]), m(r["gst"]), m(r["discount"]), m(r["total"])] for r in raw]
            tot = ["Total", str(sum(r["invoices"] for r in raw))] + [m(sum((r[k] or 0) for r in raw)) for k in
                                                                     ("taxable", "gst", "discount", "total")]
        elif kind in ("gst_rate", "hsn"):
            head = (["HSN"] if kind == "hsn" else []) + ["GST %", "Taxable value", "CGST", "SGST", "IGST", "Total tax"]
            rows = [(([r["hsn"] or "-"] if kind == "hsn" else []) + [fmt_num(r["rate"], 2)] +
                     [m(r[k]) for k in ("taxable", "cgst", "sgst", "igst", "tax")]) for r in raw]
            tot = ["Total"] + [""] * (1 if kind == "hsn" else 0) + [m(sum((r[k] or 0) for r in raw)) for k in
                                                                   ("taxable", "cgst", "sgst", "igst", "tax")]
        elif kind == "b2b_b2c":
            head = ["Category", "Invoices", "Taxable value", "GST", "Total"]
            rows = [[r["category"], str(r["invoices"]), m(r["taxable"]), m(r["gst"]), m(r["total"])] for r in raw]
            tot = ["Total", str(sum(r["invoices"] for r in raw))] + [m(sum((r[k] or 0) for r in raw)) for k in
                                                                     ("taxable", "gst", "total")]
        elif kind == "customer":
            head = ["Customer", "GSTIN", "Invoices", "Total billed", "Received", "Balance"]
            rows = [[r["customer"], r["gstin"] or "-", str(r["invoices"]), m(r["total"]), m(r["paid"]),
                     m((r["total"] or 0) - (r["paid"] or 0))] for r in raw]
            tot = ["Total", "", str(sum(r["invoices"] for r in raw))] + [
                m(sum((r["total"] or 0) for r in raw)), m(sum((r["paid"] or 0) for r in raw)),
                m(sum((r["total"] or 0) - (r["paid"] or 0) for r in raw))]
        elif kind == "item":
            head = ["Code", "Item", "Qty", "Taxable value", "Total"]
            rows = [[r["code"] or "", r["item"], fmt_num(r["qty"]), m(r["taxable"]), m(r["total"])] for r in raw]
            tot = ["Total", "", fmt_num(sum((r["qty"] or 0) for r in raw)), m(sum((r["taxable"] or 0) for r in raw)),
                   m(sum((r["total"] or 0) for r in raw))]
        else:
            head = ["Invoice", "Date", "Customer", "Total", "Received", "Balance due"]
            rows = [[r["invoice_no"], iso_to_display(r["date"]), r["customer"], m(r["total"]), m(r["paid"]),
                     m(r["total"] - r["paid"])] for r in raw]
            tot = ["Total", "", "", m(sum(r["total"] for r in raw)), m(sum(r["paid"] for r in raw)),
                   m(sum(r["total"] - r["paid"] for r in raw))]
        return head, rows, (tot if rows else None)

    def export_report_csv(self, kind, date_from, date_to, dest=None):
        head, rows, tot = self.report(kind, date_from, date_to)
        dest = dest or os.path.join(self.paths.export_dir, "report_%s_%s.csv" % (kind, datetime.now().strftime("%Y%m%d_%H%M%S")))
        with open(dest, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(rows)
            if tot:
                w.writerow(tot)
        return dest

    # ---- dashboard + Excel / PDF report export ------------------------------------------------------
    TEXT_COLUMNS = {"Date", "Month", "Customer", "GSTIN", "Code", "Item", "Invoice", "HSN", "Category"}

    def dashboard(self, date_from, date_to):
        """All numbers behind the dashboard for the period (plain floats; formatting is done by the UI/exports)."""
        db = self.db
        f = lambda v: float(v or 0)
        days = (datetime.strptime(date_to, "%Y-%m-%d") - datetime.strptime(date_from, "%Y-%m-%d")).days if (
            date_from > "2001" and date_to < "2099") else 9999
        trend_kind = "daily" if days <= 62 else "monthly"
        trend_raw = db.report_rows(trend_kind, date_from, date_to)
        cust = db.report_rows("customer", date_from, date_to)
        items = db.report_rows("item", date_from, date_to)
        gst = db.report_rows("gst_rate", date_from, date_to)
        split = db.report_rows("b2b_b2c", date_from, date_to)
        status = {"Paid": [0, 0.0], "Partly paid": [0, 0.0], "Unpaid": [0, 0.0]}
        for r in db.report_status_rows(date_from, date_to):
            bal = r["total"] - r["paid"]
            key = "Paid" if bal <= 0.004 else ("Unpaid" if r["paid"] <= 0.004 else "Partly paid")
            status[key][0] += 1
            status[key][1] += r["total"]
        sales = sum(f(r["total"]) for r in trend_raw)
        received = sum(f(r["paid"]) for r in cust)
        n = sum(r["invoices"] for r in trend_raw)
        return {
            "date_from": date_from, "date_to": date_to, "trend_kind": trend_kind,
            "kpis": {"invoices": n, "sales": sales, "taxable": sum(f(r["taxable"]) for r in trend_raw),
                     "gst": sum(f(r["gst"]) for r in trend_raw), "discount": sum(f(r["discount"]) for r in trend_raw),
                     "received": received, "outstanding": sales - received,
                     "average": (sales / n) if n else 0.0, "customers": len(cust)},
            "trend": [(iso_to_display(r["period"])[:5] if trend_kind == "daily" else r["period"], f(r["total"]))
                      for r in trend_raw],
            "top_items": [(r["item"], f(r["total"])) for r in items[:8]],
            "top_customers": [(r["customer"], f(r["total"])) for r in cust[:8]],
            "gst_split": [("GST %s%%" % fmt_num(r["rate"], 2), f(r["tax"])) for r in gst if f(r["tax"]) > 0],
            "b2b_b2c": [(r["category"], f(r["total"])) for r in split],
            "status": [(k, v[1], v[0]) for k, v in status.items() if v[0]],
        }

    def report_numeric(self, kind, date_from, date_to):
        """Like report() but numbers are returned as real numbers (for Excel)."""
        head, rows, tot = self.report(kind, date_from, date_to)

        def conv(h, v):
            if h in self.TEXT_COLUMNS or not re.fullmatch(r"-?[\d,]+(\.\d+)?", v or ""):
                return v
            x = float(v.replace(",", ""))
            return int(x) if x.is_integer() and "." not in v else x
        out = [[conv(h, v) for h, v in zip(head, r)] for r in rows]
        t = [conv(h, v) for h, v in zip(head, tot)] if tot else None
        return head, out, t

    def report_label(self, kind):
        return dict(self.REPORTS).get(kind, kind)

    def export_report_xlsx(self, kind, date_from, date_to, dest=None):
        """Excel workbook: Dashboard sheet (KPI cards + native charts), the selected report, and chart data."""
        try:
            from openpyxl import Workbook
            from openpyxl.chart import BarChart, LineChart, PieChart, Reference
            from openpyxl.chart.label import DataLabelList
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            raise ValidationError(["The 'openpyxl' package is missing. Run:  pip install openpyxl"])
        dest = dest or os.path.join(self.paths.export_dir, "report_%s_%s.xlsx" % (
            kind, datetime.now().strftime("%Y%m%d_%H%M%S")))
        dash = self.dashboard(date_from, date_to)
        k = dash["kpis"]
        st = self.get_settings()
        blue, light = "1F4E9C", "EEF3FB"
        hfont = Font(bold=True, color="FFFFFF")
        hfill = PatternFill("solid", fgColor=blue)
        thin = Side(style="thin", color="B7C6E4")
        money = '#,##0.00'
        wb = Workbook()
        ws = wb.active
        ws.title = "Dashboard"
        ws.sheet_view.showGridLines = False
        ws["A1"] = st["trade_name"]
        ws["A1"].font = Font(size=18, bold=True, color=blue)
        ws["A2"] = "Sales dashboard  |  %s to %s  |  generated %s" % (
            iso_to_display(date_from), iso_to_display(date_to), datetime.now().strftime("%d-%m-%Y %H:%M"))
        ws["A2"].font = Font(italic=True, color="555555")
        cards = (("Total sales", k["sales"], money), ("Invoices", k["invoices"], "0"), ("GST collected", k["gst"], money),
                 ("Received", k["received"], money), ("Outstanding", k["outstanding"], money),
                 ("Average invoice", k["average"], money), ("Discount given", k["discount"], money),
                 ("Customers billed", k["customers"], "0"))
        for i, (lab, val, fmt) in enumerate(cards):
            col, row = (i % 4) * 3 + 1, 4 + (i // 4) * 3
            ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + 1)
            ws.merge_cells(start_row=row + 1, start_column=col, end_row=row + 1, end_column=col + 1)
            a, b = ws.cell(row, col, lab), ws.cell(row + 1, col, val)
            a.font, a.fill, a.alignment = Font(bold=True, color="FFFFFF", size=10), PatternFill("solid", fgColor=blue), \
                Alignment(horizontal="center")
            b.font, b.number_format, b.alignment = Font(bold=True, size=16, color=blue), fmt, Alignment(horizontal="center")
            for c in (col, col + 1):
                ws.cell(row + 1, c).fill = PatternFill("solid", fgColor=light)
        for c in range(1, 13):
            ws.column_dimensions[get_column_letter(c)].width = 13
        # chart data sheet
        cd = wb.create_sheet("Chart data")
        blocks = {}
        r0 = 1
        for key, title, rows in (("trend", "Sales trend", dash["trend"]), ("items", "Top items", dash["top_items"]),
                                 ("cust", "Top customers", dash["top_customers"]),
                                 ("gst", "GST by rate", dash["gst_split"]), ("split", "B2B / B2C", dash["b2b_b2c"]),
                                 ("status", "Payment status", [(a, b) for a, b, _n in dash["status"]])):
            cd.cell(r0, 1, title).font = Font(bold=True, color=blue)
            cd.cell(r0 + 1, 1, "Label").font = Font(bold=True)
            cd.cell(r0 + 1, 2, "Amount").font = Font(bold=True)
            for i, (lab, val) in enumerate(rows):
                cd.cell(r0 + 2 + i, 1, lab)
                cd.cell(r0 + 2 + i, 2, val).number_format = money
            blocks[key] = (r0 + 2, r0 + 1 + len(rows), len(rows))
            r0 += len(rows) + 4
        cd.column_dimensions["A"].width = 34
        cd.column_dimensions["B"].width = 16

        def put_chart(chart, key, anchor, title, w=15.5, h=7.5):
            first, last, n = blocks[key]
            if n == 0:
                return
            chart.title = title
            chart.width, chart.height = w, h
            data = Reference(cd, min_col=2, min_row=first - 1, max_row=last)
            cats = Reference(cd, min_col=1, min_row=first, max_row=last)
            chart.add_data(data, titles_from_data=True)
            chart.set_categories(cats)
            ws.add_chart(chart, anchor)
        line = LineChart()
        line.y_axis.title, line.y_axis.numFmt = "Rs.", "#,##0"
        line.legend = None
        put_chart(line, "trend", "A11", "Sales trend (%s)" % dash["trend_kind"])
        bar = BarChart()
        bar.type, bar.legend = "bar", None
        put_chart(bar, "items", "G11", "Top items by sales")
        bar2 = BarChart()
        bar2.type, bar2.legend = "bar", None
        put_chart(bar2, "cust", "A27", "Top customers by sales")
        for key, anchor, title in (("gst", "G27", "GST by rate"), ("status", "A43", "Payment status"),
                                   ("split", "G43", "B2B vs B2C")):
            pie = PieChart()
            pie.dataLabels = DataLabelList()
            pie.dataLabels.showPercent = True
            put_chart(pie, key, anchor, title)
        # the selected report as a proper table
        head, rows, tot = self.report_numeric(kind, date_from, date_to)
        rs = wb.create_sheet(self.report_label(kind)[:31].replace("/", "-"))
        rs["A1"] = "%s  (%s to %s)" % (self.report_label(kind), iso_to_display(date_from), iso_to_display(date_to))
        rs["A1"].font = Font(bold=True, size=13, color=blue)
        for c, h in enumerate(head, 1):
            cell = rs.cell(3, c, h)
            cell.font, cell.fill, cell.alignment = hfont, hfill, Alignment(horizontal="center")
        for r, vals in enumerate(rows + ([tot] if tot else []), 4):
            is_tot = bool(tot) and r == 3 + len(rows) + 1
            for c, v in enumerate(vals, 1):
                cell = rs.cell(r, c, v)
                cell.border = Border(bottom=thin)
                if isinstance(v, float):
                    cell.number_format = money
                if is_tot:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill("solid", fgColor=light)
        for c, h in enumerate(head, 1):
            width = max([len(str(h))] + [len(str(rr[c - 1])) for rr in rows[:200]]) + 3
            rs.column_dimensions[get_column_letter(c)].width = min(max(width, 10), 42)
        rs.freeze_panes = "A4"
        wb.save(dest)
        return dest

    def export_report_pdf(self, kind, date_from, date_to, dest=None):
        """PDF: KPI cards, charts and the selected report table."""
        if not REPORTLAB_OK:
            raise ValidationError(["The 'reportlab' package is missing."])
        from reportlab.graphics.charts.barcharts import VerticalBarChart, HorizontalBarChart
        from reportlab.graphics.charts.lineplots import LinePlot
        from reportlab.graphics.charts.piecharts import Pie
        from reportlab.graphics.shapes import String
        from reportlab.platypus import PageBreak
        from reportlab.lib.styles import getSampleStyleSheet
        dest = dest or os.path.join(self.paths.export_dir, "report_%s_%s.pdf" % (
            kind, datetime.now().strftime("%Y%m%d_%H%M%S")))
        dash = self.dashboard(date_from, date_to)
        k = dash["kpis"]
        st = self.get_settings()
        ss = getSampleStyleSheet()
        h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor(C_BLUE), fontSize=18, alignment=TA_LEFT)
        h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor(C_BLUE), fontSize=12, spaceBefore=8)
        small = ParagraphStyle("sm", parent=ss["Normal"], fontSize=8, textColor=colors.HexColor("#555555"))
        pal = [colors.HexColor(x) for x in ("#1F4E9C", "#E67E22", "#2E9E6B", "#C62828", "#8E44AD", "#16A5C0", "#7F8C8D",
                                            "#D4AC0D")]
        W = A4[0] - 30 * mm
        story = [Paragraph(xml_escape(st["trade_name"]), h1),
                 Paragraph("Sales dashboard &nbsp;|&nbsp; %s to %s &nbsp;|&nbsp; generated %s" % (
                     iso_to_display(date_from), iso_to_display(date_to), datetime.now().strftime("%d-%m-%Y %H:%M")),
                     small), Spacer(1, 6)]
        m = lambda v: fmt_money(D("%.2f" % v))
        cards = (("Total sales", "Rs. " + m(k["sales"])), ("Invoices", str(k["invoices"])),
                 ("GST collected", "Rs. " + m(k["gst"])), ("Received", "Rs. " + m(k["received"])),
                 ("Outstanding", "Rs. " + m(k["outstanding"])), ("Average invoice", "Rs. " + m(k["average"])),
                 ("Discount given", "Rs. " + m(k["discount"])), ("Customers billed", str(k["customers"])))
        lab = ParagraphStyle("kl", parent=ss["Normal"], fontSize=7.5, textColor=colors.white, alignment=TA_CENTER)
        val = ParagraphStyle("kv", parent=ss["Normal"], fontSize=11, textColor=colors.HexColor(C_BLUE),
                             alignment=TA_CENTER, fontName="Helvetica-Bold")
        grid = [[Paragraph(c[0], lab) for c in cards[:4]], [Paragraph(c[1], val) for c in cards[:4]],
                [Paragraph(c[0], lab) for c in cards[4:]], [Paragraph(c[1], val) for c in cards[4:]]]
        kt = Table(grid, colWidths=[W / 4] * 4, rowHeights=[14, 24, 14, 24])
        kt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(C_BLUE)),
                                ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor(C_BLUE)),
                                ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor(C_LIGHT)),
                                ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor(C_LIGHT)),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white),
                                ("LINEBELOW", (0, 1), (-1, 1), 3, colors.white)]))
        story += [kt, Spacer(1, 6)]

        def short(t, n=18):
            return t if len(t) <= n else t[:n - 1] + "…"

        def bar_drawing(pairs, horizontal, w, h):
            d = Drawing(w, h)
            if not pairs:
                d.add(String(w / 2, h / 2, "No data", textAnchor="middle", fontSize=9))
                return d
            c = HorizontalBarChart() if horizontal else VerticalBarChart()
            c.x, c.y, c.width, c.height = (95 if horizontal else 38), 18, w - (110 if horizontal else 55), h - 34
            vals = [p[1] for p in pairs]
            c.data = [vals[::-1] if horizontal else vals]
            labels = [short(p[0]) for p in pairs]
            c.categoryAxis.categoryNames = labels[::-1] if horizontal else labels
            c.categoryAxis.labels.fontSize = 6.5
            if not horizontal and len(pairs) > 8:
                c.categoryAxis.labels.angle, c.categoryAxis.labels.boxAnchor = 40, "ne"
                c.categoryAxis.labels.dy = -2
            c.valueAxis.labels.fontSize = 6.5
            c.valueAxis.valueMin = 0
            c.valueAxis.labelTextFormat = "%d"
            c.bars[0].fillColor = pal[0]
            c.barWidth = 8
            d.add(c)
            return d

        def line_drawing(pairs, w, h):
            d = Drawing(w, h)
            if len(pairs) < 2:
                return bar_drawing(pairs, False, w, h)
            c = LinePlot()
            c.x, c.y, c.width, c.height = 40, 22, w - 58, h - 38
            c.data = [[(i, p[1]) for i, p in enumerate(pairs)]]
            c.lines[0].strokeColor, c.lines[0].strokeWidth = pal[0], 1.6
            c.xValueAxis.valueMin, c.xValueAxis.valueMax = 0, len(pairs) - 1
            step = max(1, len(pairs) // 8)
            c.xValueAxis.valueSteps = list(range(0, len(pairs), step))
            c.xValueAxis.labelTextFormat = lambda v: pairs[int(round(v))][0] if 0 <= int(round(v)) < len(pairs) else ""
            c.xValueAxis.labels.fontSize = 6.5
            c.yValueAxis.labels.fontSize = 6.5
            c.yValueAxis.valueMin = 0
            c.yValueAxis.labelTextFormat = "%d"
            d.add(c)
            return d

        def pie_drawing(pairs, w, h):
            d = Drawing(w, h)
            pairs = [p for p in pairs if p[1] > 0]
            if not pairs:
                d.add(String(w / 2, h / 2, "No data", textAnchor="middle", fontSize=9))
                return d
            p = Pie()
            p.x, p.y, p.width, p.height = 8, 12, h - 24, h - 24
            p.data = [x[1] for x in pairs]
            p.labels = None
            for i in range(len(pairs)):
                p.slices[i].fillColor = pal[i % len(pal)]
                p.slices[i].strokeColor = colors.white
            d.add(p)
            tot = sum(x[1] for x in pairs) or 1
            y = h - 22
            for i, x in enumerate(pairs[:8]):
                d.add(Rect(h - 8, y, 7, 7, fillColor=pal[i % len(pal)], strokeColor=None))
                d.add(String(h + 3, y, "%s  %.0f%%" % (short(x[0], 20), 100 * x[1] / tot), fontSize=7))
                y -= 12
            return d

        cw, ch = W / 2 - 4, 150
        sales_title = "Sales trend (%s)" % dash["trend_kind"]

        def titled(title, drawing):
            return [Paragraph(title, h2), drawing]
        story += [Paragraph(sales_title, h2), line_drawing(dash["trend"], W, 150)]
        two = Table([[titled("Top items by sales", bar_drawing(dash["top_items"], True, cw, ch)),
                      titled("Top customers by sales", bar_drawing(dash["top_customers"], True, cw, ch))]],
                    colWidths=[W / 2] * 2)
        two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(two)
        three = Table([[titled("GST by rate", pie_drawing(dash["gst_split"], W / 3 - 4, 120)),
                        titled("Payment status", pie_drawing([(a, b) for a, b, _n in dash["status"]], W / 3 - 4, 120)),
                        titled("B2B vs B2C", pie_drawing(dash["b2b_b2c"], W / 3 - 4, 120))]], colWidths=[W / 3] * 3)
        three.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(three)
        # detailed report
        head, rows, tot = self.report(kind, date_from, date_to)
        story += [PageBreak(), Paragraph(self.report_label(kind), h1)]
        if not rows:
            story.append(Paragraph("No data for this period.", ss["Normal"]))
        else:
            cell = ParagraphStyle("cell", parent=ss["Normal"], fontSize=7.5, leading=9)
            celr = ParagraphStyle("celr", parent=cell, alignment=TA_RIGHT)

            def num(v, c):
                return c > 0 and bool(re.fullmatch(r"-?[\d,]+(\.\d+)?", v or "")) and head[c] not in self.TEXT_COLUMNS
            data = [[Paragraph("<b>%s</b>" % xml_escape(h), ParagraphStyle("hh", parent=cell, textColor=colors.white,
                                                                             alignment=TA_CENTER)) for h in head]]
            for r in rows + ([tot] if tot else []):
                data.append([Paragraph(("<b>%s</b>" if r is tot else "%s") % xml_escape(v),
                                       celr if num(v, c) else cell) for c, v in enumerate(r)])
            t = Table(data, repeatRows=1)
            style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(C_BLUE)),
                     ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor(C_GRID)),
                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F9FE")]),
                     ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
            if tot:
                style.append(("BACKGROUND", (0, len(data) - 1), (-1, len(data) - 1), colors.HexColor(C_LIGHT)))
            t.setStyle(TableStyle(style))
            story.append(t)

        def footer(canvas, doc):
            canvas.saveState()
            canvas.setFont("Helvetica", 7)
            canvas.setFillColor(colors.HexColor("#777777"))
            canvas.drawString(15 * mm, 8 * mm, "%s - %s" % (st["trade_name"], APP_NAME))
            canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, "Page %d" % doc.page)
            canvas.restoreState()
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        SimpleDocTemplate(dest, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm,
                          bottomMargin=14 * mm, title="%s - %s" % (APP_NAME, self.report_label(kind))
                          ).build(story, onFirstPage=footer, onLaterPages=footer)
        return dest

    # ---- PDF + print ------------------------------------------------------------------------------------
    def pdf_path_for(self, invoice_no):
        return os.path.join(self.paths.pdf_dir, safe_filename(invoice_no.replace("/", "-")) + ".pdf")

    def export_pdf(self, invoice_id, dest=None):
        data = self.load_invoice(invoice_id)
        if not data:
            raise ValidationError(["Invoice not found."])
        doc = self.build_doc(data, invoice_id=invoice_id)
        dest = dest or self.pdf_path_for(data["invoice_no"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        return InvoicePdfRenderer().render(doc, dest)

    @staticmethod
    def print_pdf(path):
        """Send the SAME PDF file to the OS print system (so print == PDF)."""
        try:
            if sys.platform.startswith("win"):
                try:
                    os.startfile(path, "print")           # default PDF app prints to default printer
                    return "Sent to the default printer."
                except OSError:
                    os.startfile(path)                     # viewer has no print verb: open it
                    return "Opened in your PDF viewer - press Ctrl+P to print."
            opener = ["lp", path] if (sys.platform != "darwin" and shutil.which("lp")) else \
                     ["open" if sys.platform == "darwin" else "xdg-open", path]
            subprocess.Popen(opener)
            return "Sent to the system print/viewer."
        except Exception as exc:
            raise RuntimeError("Could not start printing: %s" % exc)

    # ---- backup / restore ------------------------------------------------------------------------------------
    @staticmethod
    def backup_filename(prefix="JewelleryInvoice_backup"):
        return "%s_%s.db" % (prefix, datetime.now().strftime("%Y%m%d_%H%M%S"))

    def create_backup(self, dest_file=None, prefix="JewelleryInvoice_backup"):
        """dest_file None -> default /backup folder; otherwise exact user-chosen path."""
        if dest_file is None:
            dest_file = os.path.join(self.paths.backup_dir, self.backup_filename(prefix))
            base, ext = os.path.splitext(dest_file)
            n = 1
            while os.path.exists(dest_file):          # never overwrite an earlier default backup
                dest_file = "%s_%d%s" % (base, n, ext)
                n += 1
        if os.path.splitext(dest_file)[1].lower() not in (".db", ".sqlite"):
            dest_file += ".db"
        dest_file = os.path.abspath(dest_file)
        if os.path.normcase(dest_file) == os.path.normcase(os.path.abspath(self.paths.db_path)):
            raise BackupError("Choose a different file: you cannot back up over the live database.")
        os.makedirs(os.path.dirname(dest_file), exist_ok=True)
        tmp = dest_file + ".part"
        try:
            self.db.backup_to(tmp)
            ok, msg = Database.validate_file(tmp)
            if not ok:
                raise BackupError("Backup verification failed: " + msg)
            os.replace(tmp, dest_file)
        except (OSError, sqlite3.Error) as exc:
            raise BackupError("Backup failed: %s" % exc)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        return dest_file

    def list_backup_files(self):
        """[(file name, modified timestamp, size)] newest first, from the default backup folder."""
        out = []
        try:
            for n in os.listdir(self.paths.backup_dir):
                if n.lower().endswith((".db", ".sqlite")):
                    st = os.stat(os.path.join(self.paths.backup_dir, n))
                    out.append((n, st.st_mtime, st.st_size))
        except OSError:
            pass
        return sorted(out, key=lambda x: x[1], reverse=True)

    def validate_backup(self, path):
        return Database.validate_file(path)

    def restore_backup(self, path):
        """Validate -> auto-backup current data -> replace. Rolls back if anything fails."""
        ok, msg = Database.validate_file(path)
        if not ok:
            raise BackupError(msg)
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(self.paths.db_path)):
            raise BackupError("That is the live database itself. Choose a backup file.")
        safety = self.create_backup(prefix="AutoBackup_before_restore")
        try:
            self.db.restore_from(path)
            res = self.db.conn.execute("PRAGMA integrity_check").fetchone()[0]
            if res != "ok":
                raise sqlite3.DatabaseError("integrity check after restore failed")
        except (sqlite3.Error, OSError) as exc:
            try:                                          # roll back to the state before restore
                self.db.restore_from(safety)
            except Exception:
                pass
            raise BackupError("Restore failed and your previous data was kept. (%s)" % exc)
        return safety


def _read_xlsx_rows(path):
    """Minimal stdlib .xlsx reader -> list of rows (list of str). First worksheet only."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheets:
            raise ValueError("No worksheet found in the Excel file.")
        root = ET.fromstring(z.read(sheets[0]))
    rows = []
    for row in root.iter("{%s}row" % ns["m"]):
        cells = {}
        for c in row.findall("m:c", ns):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r", "A")).group(0):
                col = col * 26 + (ord(ch) - 64)
            t = c.get("t")
            if t == "s":
                v = c.find("m:v", ns)
                val = shared[int(v.text)] if v is not None and v.text is not None else ""
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            else:
                v = c.find("m:v", ns)
                val = v.text if v is not None and v.text is not None else ""
            cells[col] = val
        if cells:
            rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)])
    return rows


def read_item_rows_from_file(path):
    """Items from .xlsx / .csv / .txt as [(name, rates_text)].
    A header row is detected: its 'Description'/'Item' column holds the names and a
    'Rates Used' / 'Rate(s)' column (if present) holds the rate list, e.g. '100, 105, 220'."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        rows = _read_xlsx_rows(path)
    elif ext in (".csv", ".txt"):
        with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
            rows = list(csv.reader(fh))
    else:
        raise ValueError("Unsupported file type. Use .xlsx, .csv or .txt")
    name_heads = {"description", "item", "items", "item name", "item description", "name", "particulars"}
    other_heads = {"s.no.", "s.no", "sr no", "sr.no", "sl no", "sno"}
    name_col = rate_col = None
    out, seen = [], set()
    for r in rows:
        cells = [str(c).strip() for c in r]
        low = [c.lower() for c in cells]
        if name_col is None and any(c in name_heads for c in low):        # header row
            name_col = next(i for i, c in enumerate(low) if c in name_heads)
            for i, c in enumerate(low):
                if "rates used" in c or c in ("rate", "rates", "rate list"):
                    rate_col = i
            continue
        if any(c in name_heads or c in other_heads for c in low):
            continue
        if name_col is not None:
            name = cells[name_col] if name_col < len(cells) else ""
            rates = cells[rate_col] if rate_col is not None and rate_col < len(cells) else ""
        else:
            name = next((c for c in cells if c and not is_number(c)), "")
            rates = ""
        if name and not is_number(name) and name.lower() not in seen:
            seen.add(name.lower())
            out.append((name, rates))
    if not out:
        raise ValueError("No item names found in the file.")
    return out


def read_item_names_from_file(path):
    return [n for n, _ in read_item_rows_from_file(path)]


# ==========================================================================
#  SECTION 6 - FRONT-END (PySide6). No SQL, no calculations beyond calling the service.
# ==========================================================================

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Qt
    QT_OK = True
except ImportError:
    QT_OK = False

STYLE_SHEET = """
* { font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 10pt; }
QMainWindow, QDialog, QWidget#root { background: #FFFFFF; }
QFrame#banner { background: #1F4E9C; border-bottom: 4px solid #C62828; }
QLabel#bannerTitle { color: #FFFFFF; font-size: 17pt; font-weight: 700; }
QLabel#bannerSub { color: #DCE7FA; font-size: 10pt; }
QPushButton#bannerBtn { background: transparent; color: #FFFFFF; border: 1px solid #9DB7E6; padding: 4px 10px; }
QPushButton#bannerBtn:hover { background: #2A62BE; }
QTabWidget::pane { border: none; border-top: 1px solid #C9D6EE; }
QTabBar::tab { background: #EEF3FB; color: #1F4E9C; padding: 8px 16px; border: 1px solid #C9D6EE;
               border-bottom: none; margin-right: 2px; font-weight: 600; }
QTabBar::tab:selected { background: #FFFFFF; color: #C62828; border-top: 3px solid #C62828; }
QTabBar::tab:hover:!selected { background: #DCE7FA; }
QGroupBox { border: 1px solid #C9D6EE; border-radius: 6px; margin-top: 14px; padding: 12px 8px 8px 8px;
            font-weight: 600; color: #1F4E9C; background: #FFFFFF; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QLabel { color: #1B2A41; }
QLineEdit, QPlainTextEdit, QDateEdit, QComboBox, QDoubleSpinBox {
    border: 1px solid #B7C6E4; border-radius: 4px; padding: 4px 6px; background: #FFFFFF;
    selection-background-color: #1F4E9C; selection-color: #FFFFFF; }
QLineEdit:focus, QPlainTextEdit:focus, QDateEdit:focus, QComboBox:focus { border: 1px solid #1F4E9C; }
QLineEdit[readOnly="true"] { background: #EEF3FB; color: #1F4E9C; font-weight: 700; }
QPushButton { background: #1F4E9C; color: #FFFFFF; border: none; border-radius: 4px; padding: 7px 14px;
              font-weight: 600; }
QPushButton:hover { background: #2A62BE; }
QPushButton:pressed { background: #173B78; }
QPushButton:disabled { background: #A9B8D6; }
QPushButton#danger { background: #C62828; }
QPushButton#danger:hover { background: #E03A3A; }
QPushButton#danger:pressed { background: #9E1F1F; }
QPushButton#secondary { background: #FFFFFF; color: #1F4E9C; border: 1px solid #1F4E9C; }
QPushButton#secondary:hover { background: #EEF3FB; }
QHeaderView::section { background: #1F4E9C; color: #FFFFFF; padding: 6px; border: none;
                       border-right: 1px solid #3A66B3; font-weight: 600; }
QTableWidget { gridline-color: #D5DEF0; alternate-background-color: #F4F7FD; border: 1px solid #B7C6E4;
               selection-background-color: #DCE7FA; selection-color: #10285A; }
QLabel#grand { color: #C62828; font-size: 18pt; font-weight: 800; }
QLabel#totalLabel { color: #1F4E9C; font-weight: 600; }
QLabel#words { color: #555555; font-style: italic; }
QTextBrowser { border: 1px solid #B7C6E4; background: #FFFFFF; }
QStatusBar { background: #EEF3FB; color: #1F4E9C; }
QSplitter::handle { background: #C9D6EE; width: 4px; }
"""

(COL_SL, COL_CODE, COL_ITEM, COL_HSN, COL_QTY, COL_RATE, COL_DISC, COL_GST, COL_TAXABLE, COL_GSTAMT,
 COL_TOTAL) = range(11)
COL_AMT = COL_TAXABLE        # (old name) taxable value of the row = amount less discount


def _regex_validator(pattern, parent):
    return QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(pattern), parent)


if QT_OK:

    class ItemComboDelegate(QtWidgets.QStyledItemDelegate):
        """Item Description column: searchable drop-down fed by the item master.
        Type to filter (matches anywhere in the name) or pick from the list; a
        brand-new name can also be typed and is added to the list on save."""

        def __init__(self, names_provider, parent=None):
            super().__init__(parent)
            self._names = names_provider

        def createEditor(self, parent, option, index):
            combo = QtWidgets.QComboBox(parent)
            combo.setEditable(True)
            combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            combo.setMaxVisibleItems(15)
            combo.addItems(self._names())
            comp = QtWidgets.QCompleter(combo.model(), combo)
            comp.setFilterMode(Qt.MatchContains)
            comp.setCaseSensitivity(Qt.CaseInsensitive)
            comp.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
            combo.setCompleter(comp)
            combo.activated.connect(lambda _i, c=combo: self._commit(c))
            comp.activated[str].connect(lambda t, c=combo: (c.setEditText(t), self._commit(c)))
            return combo

        def _commit(self, combo):
            self.commitData.emit(combo)
            self.closeEditor.emit(combo, QtWidgets.QAbstractItemDelegate.NoHint)

        def setEditorData(self, editor, index):
            text = index.data(Qt.EditRole) or ""
            i = editor.findText(text, Qt.MatchFixedString)
            if i >= 0:
                editor.setCurrentIndex(i)
            else:
                editor.setCurrentIndex(-1)
                editor.setEditText(text)
            QtCore.QTimer.singleShot(0, editor.lineEdit().selectAll)

        def setModelData(self, editor, model, index):
            model.setData(index, editor.currentText().strip(), Qt.EditRole)

        def updateEditorGeometry(self, editor, option, index):
            editor.setGeometry(option.rect)

        def paint(self, painter, option, index):
            super().paint(painter, option, index)
            # small drop-down hint so users see the cell is a list
            r = option.rect
            painter.save()
            painter.setPen(QtGui.QColor("#1F4E9C"))
            painter.drawText(r.adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter, "\u25BE")
            painter.restore()

    class RateComboDelegate(QtWidgets.QStyledItemDelegate):
        """Rate column: editable drop-down listing the rates used before for the row's item.
        Any other number can still be typed."""

        def __init__(self, rates_provider, parent=None):
            super().__init__(parent)
            self._rates = rates_provider
            self._rx = r"^\d{0,9}(\.\d{0,2})?$"

        def _item_rates(self, index):
            return self._rates(index.sibling(index.row(), COL_ITEM).data(Qt.EditRole) or "")

        def createEditor(self, parent, option, index):
            combo = QtWidgets.QComboBox(parent)
            combo.setEditable(True)
            combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            combo.addItems(self._item_rates(index))
            le = combo.lineEdit()
            le.setValidator(_regex_validator(self._rx, le))
            le.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            combo.activated.connect(lambda _i, c=combo: (self.commitData.emit(c),
                                                         self.closeEditor.emit(c, QtWidgets.QAbstractItemDelegate.NoHint)))
            return combo

        def setEditorData(self, editor, index):
            editor.setCurrentIndex(-1)
            editor.setEditText(index.data(Qt.EditRole) or "")
            QtCore.QTimer.singleShot(0, editor.lineEdit().selectAll)

        def setModelData(self, editor, model, index):
            model.setData(index, editor.currentText().strip(), Qt.EditRole)

        def updateEditorGeometry(self, editor, option, index):
            editor.setGeometry(option.rect)

        def paint(self, painter, option, index):
            has_rates = bool(self._item_rates(index))
            if has_rates:                       # leave room so the arrow never covers the number
                narrowed = QtWidgets.QStyleOptionViewItem(option)
                narrowed.rect = option.rect.adjusted(0, 0, -14, 0)
                super().paint(painter, narrowed, index)
            else:
                super().paint(painter, option, index)
            if has_rates:
                painter.save()
                painter.setPen(QtGui.QColor("#1F4E9C"))
                painter.drawText(option.rect.adjusted(0, 0, -5, 0), Qt.AlignRight | Qt.AlignVCenter, "\u25BE")
                painter.restore()

    class NumberDelegate(QtWidgets.QStyledItemDelegate):
        def __init__(self, max_int=9, decimals=2, parent=None):
            super().__init__(parent)
            self._rx = r"^\d{0,%d}(\.\d{0,%d})?$" % (max_int, decimals)

        def createEditor(self, parent, option, index):
            ed = QtWidgets.QLineEdit(parent)
            ed.setValidator(_regex_validator(self._rx, ed))
            ed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return ed

        def setEditorData(self, editor, index):
            editor.setText(index.data(Qt.EditRole) or "")
            QtCore.QTimer.singleShot(0, editor.selectAll)

    class CodeDelegate(QtWidgets.QStyledItemDelegate):
        """Plain text editor limited to letters/digits/hyphen (item code) or digits only (HSN)."""

        def __init__(self, pattern, align=Qt.AlignLeft, parent=None):
            super().__init__(parent)
            self._rx, self._align = pattern, align

        def createEditor(self, parent, option, index):
            ed = QtWidgets.QLineEdit(parent)
            ed.setValidator(_regex_validator(self._rx, ed))
            ed.setAlignment(self._align | Qt.AlignVCenter)
            return ed

        def setEditorData(self, editor, index):
            editor.setText(index.data(Qt.EditRole) or "")
            QtCore.QTimer.singleShot(0, editor.selectAll)

    class ItemTable(QtWidgets.QTableWidget):
        """Invoice grid. Computes row figures through the backend service."""
        dataEdited = QtCore.Signal()
        HEADERS = ["Sl", "Code", "Item Description", "HSN", "Qty", "Rate", "Disc %", "GST %", "Taxable",
                   "GST Amt", "Total"]

        def __init__(self, service, parent=None):
            super().__init__(0, len(self.HEADERS), parent)
            self.service = service
            self._busy = False
            self.default_gst = "3"
            self.default_hsn = "7117"
            self.setHorizontalHeaderLabels(self.HEADERS)
            self.setAlternatingRowColors(True)
            self.setEditTriggers(QtWidgets.QAbstractItemView.AllEditTriggers)
            self.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
            self.verticalHeader().setVisible(False)
            self.verticalHeader().setDefaultSectionSize(30)
            hh = self.horizontalHeader()
            hh.setSectionResizeMode(COL_ITEM, QtWidgets.QHeaderView.Stretch)
            for c, w in ((COL_SL, 30), (COL_CODE, 66), (COL_HSN, 58), (COL_QTY, 54), (COL_RATE, 84),
                         (COL_DISC, 54), (COL_GST, 50), (COL_TAXABLE, 86), (COL_GSTAMT, 76), (COL_TOTAL, 92)):
                hh.setSectionResizeMode(c, QtWidgets.QHeaderView.Fixed)
                self.setColumnWidth(c, w)
            self.setItemDelegateForColumn(COL_ITEM, ItemComboDelegate(self.service.list_item_names, self))
            self.setItemDelegateForColumn(COL_CODE, CodeDelegate(r"^[A-Za-z0-9-]{0,16}$", Qt.AlignLeft, self))
            self.setItemDelegateForColumn(COL_HSN, CodeDelegate(r"^\d{0,8}$", Qt.AlignCenter, self))
            self.setItemDelegateForColumn(COL_QTY, NumberDelegate(7, 3, self))
            self._rate_cache = {}
            self.setItemDelegateForColumn(COL_RATE, RateComboDelegate(self.item_rates, self))
            self.setItemDelegateForColumn(COL_DISC, NumberDelegate(3, 2, self))
            self.setItemDelegateForColumn(COL_GST, NumberDelegate(3, 2, self))
            self.itemChanged.connect(self._on_changed)
            self.add_row()

        def item_rates(self, name):
            """Cached list of rates used before for an item (empty if none)."""
            key = (name or "").strip().lower()
            if key not in self._rate_cache:
                self._rate_cache[key] = self.service.get_item_rates(name) if key else []
            return self._rate_cache[key]

        def reset_rate_cache(self):
            self._rate_cache = {}
            self.viewport().update()

        # -- row helpers
        def _cell(self, text="", editable=True, align=Qt.AlignRight, bold=False):
            it = QtWidgets.QTableWidgetItem(text)
            it.setTextAlignment(align | Qt.AlignVCenter)
            flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
            if editable:
                flags |= Qt.ItemIsEditable
            else:
                it.setBackground(QtGui.QColor("#F1F5FC"))
            it.setFlags(flags)
            if bold:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            return it

        def add_row(self, name="", qty="", rate="", gst=None, code="", hsn=None, disc=""):
            self._busy = True
            try:
                r = self.rowCount()
                self.insertRow(r)
                self.setItem(r, COL_SL, self._cell(str(r + 1), False, Qt.AlignCenter))
                self.setItem(r, COL_CODE, self._cell(code, True, Qt.AlignLeft))
                self.setItem(r, COL_ITEM, self._cell(name, True, Qt.AlignLeft))
                self.setItem(r, COL_HSN, self._cell(self.default_hsn if hsn is None else hsn, True, Qt.AlignCenter))
                self.setItem(r, COL_QTY, self._cell(qty))
                self.setItem(r, COL_RATE, self._cell(rate))
                self.setItem(r, COL_DISC, self._cell(disc))
                self.setItem(r, COL_GST, self._cell(self.default_gst if gst is None else gst))
                for c in (COL_TAXABLE, COL_GSTAMT):
                    self.setItem(r, c, self._cell("", False))
                self.setItem(r, COL_TOTAL, self._cell("", False, bold=True))
            finally:
                self._busy = False
            self._recalc_row(r)
            return r

        def _txt(self, r, c):
            it = self.item(r, c)
            return it.text().strip() if it else ""

        def _recalc_row(self, r):
            self._busy = True
            try:
                if not self._txt(r, COL_QTY) and not self._txt(r, COL_RATE):
                    vals = ("", "", "")
                else:
                    res = self.service.calc_line(self._txt(r, COL_QTY), self._txt(r, COL_RATE),
                                                 self._txt(r, COL_GST), self._txt(r, COL_DISC))
                    vals = (fmt_money(res["taxable"]), fmt_money(res["gst_amount"]), fmt_money(res["total"]))
                for c, v in zip((COL_TAXABLE, COL_GSTAMT, COL_TOTAL), vals):
                    self.item(r, c).setText(v)
            finally:
                self._busy = False

        def _renumber(self):
            self._busy = True
            try:
                for r in range(self.rowCount()):
                    self.item(r, COL_SL).setText(str(r + 1))
            finally:
                self._busy = False

        def row_is_blank(self, r):
            return not (self._txt(r, COL_ITEM) or self._txt(r, COL_QTY) or self._txt(r, COL_RATE))

        def _ensure_blank_tail(self):
            if self.rowCount() == 0 or not self.row_is_blank(self.rowCount() - 1):
                self.add_row()

        def _fill_from_item(self, r, name):
            d = self.service.get_item_defaults(name)
            self.item(r, COL_CODE).setText((d or {}).get("code") or "")
            self.item(r, COL_HSN).setText((d or {}).get("hsn") or self.default_hsn)
            if d:
                rates = self.item_rates(name)
                if not self._txt(r, COL_RATE):
                    if len(rates) == 1:                      # only one rate ever used: fill it
                        self.item(r, COL_RATE).setText(rates[0])
                    elif d["default_rate"]:                  # your own default rate for the item
                        self.item(r, COL_RATE).setText(fmt_num(D("%.2f" % d["default_rate"]), 2))
                if d["default_gst"] is not None:
                    self.item(r, COL_GST).setText(fmt_num(d["default_gst"], 2))

        def _on_changed(self, item):
            if self._busy:
                return
            r, c = item.row(), item.column()
            if c == COL_ITEM and item.text().strip():
                self._busy = True
                try:
                    self._fill_from_item(r, item.text())
                finally:
                    self._busy = False
            elif c == COL_CODE and item.text().strip():
                d = self.service.get_item_by_code(item.text())
                self._busy = True
                try:
                    if d:                                    # typing a known code picks the item
                        self.item(r, COL_ITEM).setText(d["name"])
                        self.item(r, COL_CODE).setText(d["code"])
                        self._fill_from_item(r, d["name"])
                finally:
                    self._busy = False
            if c in (COL_ITEM, COL_CODE, COL_HSN, COL_QTY, COL_RATE, COL_DISC, COL_GST):
                self._recalc_row(r)
                self._ensure_blank_tail()
                self.dataEdited.emit()

        # -- public API
        def lines(self):
            return [{"name": self._txt(r, COL_ITEM), "code": self._txt(r, COL_CODE), "hsn": self._txt(r, COL_HSN),
                     "qty": self._txt(r, COL_QTY), "rate": self._txt(r, COL_RATE), "disc": self._txt(r, COL_DISC),
                     "gst": self._txt(r, COL_GST)} for r in range(self.rowCount())]

        def set_lines(self, lines):
            self._busy = True
            self.setRowCount(0)
            self._busy = False
            for l in lines:
                self.add_row(l.get("name", ""), l.get("qty", ""), l.get("rate", ""), l.get("gst", ""),
                             l.get("code", ""), l.get("hsn") if l.get("hsn") is not None else None,
                             l.get("disc", ""))
            self._ensure_blank_tail()
            self.dataEdited.emit()

        def clear_all(self):
            self.set_lines([])

        def apply_discount_to_all(self, pct):
            for r in range(self.rowCount()):
                if not self.row_is_blank(r):
                    self._busy = True
                    self.item(r, COL_DISC).setText(pct)
                    self._busy = False
                    self._recalc_row(r)
            self.dataEdited.emit()

        def delete_current_row(self):
            r = self.currentRow()
            if r < 0:
                return False
            self.removeRow(r)
            self._ensure_blank_tail()
            self._renumber()
            self.dataEdited.emit()
            return True

    class PreviewPane(QtWidgets.QScrollArea):
        """Invoice preview: the invoice is laid out on a fixed-width 'page' and scaled to the pane,
        so it looks the same at any window size (and like the exported PDF)."""
        PAGE_W = 780

        def __init__(self, parent=None):
            super().__init__(parent)
            self._pix = None
            self._text = ""
            self._lbl = QtWidgets.QLabel()
            self._lbl.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            self.setWidget(self._lbl)
            self.setWidgetResizable(False)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.setStyleSheet("QScrollArea { background: #EEF3FB; border: 1px solid #B7C6E4; }")

        def toPlainText(self):
            return self._text

        @staticmethod
        def _qr_image(value):
            m = qr_matrix(value)
            if not m:
                return None
            n, scale, quiet = len(m), 4, 2
            size = (n + 2 * quiet) * scale
            img = QtGui.QImage(size, size, QtGui.QImage.Format_RGB32)
            img.fill(QtGui.QColor("white"))
            p = QtGui.QPainter(img)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor("black"))
            for r in range(n):
                for c in range(n):
                    if m[r][c]:
                        p.drawRect((c + quiet) * scale, (r + quiet) * scale, scale, scale)
            p.end()
            return img

        def show_doc(self, doc):
            td = QtGui.QTextDocument()
            td.setDocumentMargin(16)
            name = qr_name = None
            logo = doc["seller"].get("logo_bytes")
            if logo:
                img = QtGui.QImage.fromData(logo)
                if not img.isNull():
                    name = "sbm_logo"
                    td.addResource(QtGui.QTextDocument.ImageResource, QtCore.QUrl(name), img)
            ein = doc.get("einvoice")
            if ein and ein.get("signed_qr"):
                qimg = self._qr_image(ein["signed_qr"])
                if qimg is not None:
                    qr_name = "sbm_qr"
                    td.addResource(QtGui.QTextDocument.ImageResource, QtCore.QUrl(qr_name), qimg)
            td.setHtml(InvoiceHtmlRenderer().render(doc, name, qr_name))
            td.setTextWidth(self.PAGE_W)
            size = td.size().toSize()
            ratio = 2
            pm = QtGui.QPixmap(size.width() * ratio, max(size.height(), 400) * ratio)
            pm.fill(QtGui.QColor("white"))
            painter = QtGui.QPainter(pm)
            painter.scale(ratio, ratio)
            td.drawContents(painter)
            painter.end()
            self._pix, self._text = pm, td.toPlainText()
            self._rescale()

        def _rescale(self):
            if self._pix is None:
                return
            w = max(240, self.width() - 26)
            scaled = self._pix.scaledToWidth(w, Qt.SmoothTransformation)
            self._lbl.setPixmap(scaled)
            self._lbl.resize(scaled.size())

        def resizeEvent(self, ev):
            super().resizeEvent(ev)
            self._rescale()

    # ------------------------------------------------------------------ dialogs
    class BackupDialog(QtWidgets.QDialog):
        """Default-folder backup or custom location. result_path set on success."""

        def __init__(self, service, parent=None, heading=None):
            super().__init__(parent)
            self.service = service
            self.result_path = None
            self.setWindowTitle("Backup Data")
            self.setMinimumWidth(480)
            lay = QtWidgets.QVBoxLayout(self)
            lay.addWidget(QtWidgets.QLabel("<b>%s</b>" % html.escape(heading or "Back up your billing data")))
            lay.addWidget(QtWidgets.QLabel("The whole database (all invoices, customers, items and settings) "
                                           "is saved as a .db file with the date and time in its name."))
            self.btn_default = QtWidgets.QPushButton("Backup to Default Folder")
            self.lbl_default = QtWidgets.QLabel(service.paths.backup_dir)
            self.lbl_default.setWordWrap(True)
            self.lbl_default.setStyleSheet("color:#555;")
            self.btn_manual = QtWidgets.QPushButton("Choose Location...")
            self.btn_manual.setObjectName("secondary")
            self.btn_cancel = QtWidgets.QPushButton("Cancel")
            self.btn_cancel.setObjectName("secondary")
            lay.addWidget(self.btn_default)
            lay.addWidget(self.lbl_default)
            lay.addWidget(self.btn_manual)
            lay.addSpacing(6)
            lay.addWidget(self.btn_cancel)
            self.btn_default.clicked.connect(self._default)
            self.btn_manual.clicked.connect(self._manual)
            self.btn_cancel.clicked.connect(self.reject)

        def _run(self, dest):
            try:
                self.result_path = self.service.create_backup(dest)
            except BackupError as exc:
                QtWidgets.QMessageBox.critical(self, "Backup failed", str(exc))
                return
            QtWidgets.QMessageBox.information(self, "Backup complete", "Backup saved to:\n%s" % self.result_path)
            self.accept()

        def _default(self):
            self._run(None)

        def _manual(self):
            suggested = os.path.join(self.service.paths.backup_dir, self.service.backup_filename())
            fn, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Save Backup As", suggested, "SQLite Database (*.db *.sqlite)")
            if fn:
                self._run(fn)

    # ------------------------------------------------------------------ small UI helpers
    def _make_table(headers, stretch=None, multi=False):
        t = QtWidgets.QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        t.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection if multi
                           else QtWidgets.QAbstractItemView.SingleSelection)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False)
        hh = t.horizontalHeader()
        for c in range(len(headers)):
            hh.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeToContents)
        if stretch is not None:
            hh.setSectionResizeMode(stretch, QtWidgets.QHeaderView.Stretch)
        return t

    def _put(t, r, c, text, right=False, user=None, center=False):
        it = QtWidgets.QTableWidgetItem(text)
        if right:
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        elif center:
            it.setTextAlignment(Qt.AlignCenter)
        if user is not None:
            it.setData(Qt.UserRole, user)
        t.setItem(r, c, it)

    def _state_combo():
        cb = QtWidgets.QComboBox()
        cb.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(16)
        cb.addItem("", "")
        for code in sorted(INDIAN_STATES):
            cb.addItem("%s - %s" % (code, INDIAN_STATES[code]), code)
        return cb

    def _combo_code(cb):
        return cb.currentData() or ""

    def _set_combo_code(cb, code):
        i = cb.findData(code or "")
        cb.setCurrentIndex(i if i >= 0 else 0)

    def _date_edit(d=None):
        e = QtWidgets.QDateEdit(d or QtCore.QDate.currentDate())
        e.setCalendarPopup(True)
        e.setDisplayFormat("dd-MM-yyyy")
        return e

    def _info(parent, title, text):
        QtWidgets.QMessageBox.information(parent, title, text)

    def _warn(parent, title, text):
        QtWidgets.QMessageBox.warning(parent, title, text)

    def _validation_text(exc, limit=12):
        return "\n".join("• " + m for m in exc.messages[:limit])

    def copy_file_to_clipboard(path):
        """Put the file itself on the clipboard so it can be pasted (Ctrl+V) into a WhatsApp chat or a mail."""
        md = QtCore.QMimeData()
        md.setUrls([QtCore.QUrl.fromLocalFile(path)])
        QtWidgets.QApplication.clipboard().setMimeData(md)

    def _btn(text, slot, name=None, tip=None):
        b = QtWidgets.QPushButton(text)
        if name:
            b.setObjectName(name)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(lambda _c=False: slot())
        return b

    # ------------------------------------------------------------------ dialogs
    class PaymentDialog(QtWidgets.QDialog):
        """Record a payment received against one invoice."""

        def __init__(self, service, invoice_id, parent=None):
            super().__init__(parent)
            self.service = service
            self.invoice_id = invoice_id
            info = service.invoice_payment_info(invoice_id)
            self.setWindowTitle("Record Payment - %s" % info["invoice_no"])
            lay = QtWidgets.QVBoxLayout(self)
            lay.addWidget(QtWidgets.QLabel("Invoice total: <b>Rs. %s</b> &nbsp; Received: <b>%s</b> &nbsp; "
                                           "Balance: <b>%s</b>" % (fmt_money(info["total"]), fmt_money(info["paid"]),
                                                                    fmt_money(info["balance"]))))
            f = QtWidgets.QFormLayout()
            self.d = _date_edit()
            self.amt = QtWidgets.QLineEdit(fmt_num(info["balance"], 2) if info["balance"] > 0 else "")
            self.amt.setValidator(_regex_validator(r"^\d{0,9}(\.\d{0,2})?$", self.amt))
            self.mode = QtWidgets.QComboBox()
            self.mode.addItems(PAYMENT_MODES)
            self.ref = QtWidgets.QLineEdit()
            self.ref.setPlaceholderText("UPI ref / cheque no (optional)")
            self.notes = QtWidgets.QLineEdit()
            f.addRow("Date", self.d)
            f.addRow("Amount (Rs.)", self.amt)
            f.addRow("Mode", self.mode)
            f.addRow("Reference", self.ref)
            f.addRow("Notes", self.notes)
            lay.addLayout(f)
            bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
            bb.accepted.connect(self._save)
            bb.rejected.connect(self.reject)
            lay.addWidget(bb)

        def _save(self):
            try:
                self.service.add_payment(self.invoice_id, self.d.date().toString("yyyy-MM-dd"), self.amt.text(),
                                         self.mode.currentText(), self.ref.text(), self.notes.text())
            except ValidationError as exc:
                _warn(self, "Please check", _validation_text(exc))
                return
            self.accept()

    class EmailDialog(QtWidgets.QDialog):
        """Send the invoice PDF by e-mail (through the user's own mail account) or open the mail app."""
        sent = QtCore.Signal(object)

        def __init__(self, service, invoice_id, pdf_path, open_url, parent=None):
            super().__init__(parent)
            self.service, self.pdf_path, self._open_url = service, pdf_path, open_url
            self.setWindowTitle("E-mail invoice")
            self.setMinimumWidth(560)
            parts = service.email_parts(invoice_id)
            lay = QtWidgets.QVBoxLayout(self)
            f = QtWidgets.QFormLayout()
            self.to = QtWidgets.QLineEdit(parts["to"])
            self.subject = QtWidgets.QLineEdit(parts["subject"])
            self.body = QtWidgets.QPlainTextEdit(parts["body"])
            self.body.setFixedHeight(150)
            f.addRow("To", self.to)
            f.addRow("Subject", self.subject)
            f.addRow("Message", self.body)
            f.addRow("Attachment", QtWidgets.QLabel(os.path.basename(pdf_path)))
            lay.addLayout(f)
            self.status = QtWidgets.QLabel("")
            self.status.setWordWrap(True)
            lay.addWidget(self.status)
            row = QtWidgets.QHBoxLayout()
            self.b_send = _btn("Send now", self._send, tip="Uses the mail account set up in Settings")
            self.b_mailto = _btn("Open in my mail app", self._mailto, "secondary",
                                 "Opens your default mail program; attach the PDF yourself")
            b_close = _btn("Close", self.reject, "secondary")
            row.addWidget(self.b_send)
            row.addWidget(self.b_mailto)
            row.addStretch()
            row.addWidget(b_close)
            lay.addLayout(row)
            if not service.smtp_ready():
                self.b_send.setEnabled(False)
                self.status.setText("Direct sending is not set up (Settings > E-mail & WhatsApp). "
                                    "You can still open the message in your mail app.")
            self.sent.connect(self._done)
            self._thread = None

        def _send(self):
            pwd = None
            if not self.service.get_settings()["smtp_password"]:
                pwd, ok = QtWidgets.QInputDialog.getText(
                    self, "E-mail password", "Password / app password for %s:" %
                    self.service.get_settings()["smtp_user"], QtWidgets.QLineEdit.Password)
                if not ok or not pwd:
                    return
            self.b_send.setEnabled(False)
            self.status.setText("Sending...")
            to, subj, body, path = self.to.text().strip(), self.subject.text(), self.body.toPlainText(), self.pdf_path

            def work():
                try:
                    self.service.send_email(to, subj, body, path, password=pwd)
                    self.sent.emit(None)
                except ValidationError as exc:
                    self.sent.emit("\n".join(exc.messages))
                except Exception as exc:                     # never let the worker die silently
                    self.sent.emit(str(exc))
            self._thread = threading.Thread(target=work, daemon=True)
            self._thread.start()

        def _done(self, err):
            self.b_send.setEnabled(True)
            if err:
                self.status.setText("<span style='color:#C62828;'>%s</span>" % html.escape(err))
            else:
                self.status.setText("<span style='color:#1B7F3B;'>E-mail sent.</span>")
                _info(self, "E-mail", "The e-mail was sent to %s." % self.to.text().strip())
                self.accept()

        def _mailto(self):
            link = self.service.mailto_link(self.to.text().strip(), self.subject.text(), self.body.toPlainText())
            copy_file_to_clipboard(self.pdf_path)
            self._open_url(link)
            self._open_url(QtCore.QUrl.fromLocalFile(os.path.dirname(self.pdf_path)))
            self.status.setText("Your mail app was opened and the PDF is <b>copied</b>: click in the message "
                                "and press <b>Ctrl+V</b> to attach it. (If that does not work, "
                                "drag <b>%s</b> from the folder that opened.)" % html.escape(
                                    os.path.basename(self.pdf_path)))

    # ------------------------------------------------------------------ tab panels
    class InvoicesPanel(QtWidgets.QWidget):
        """Register of all saved invoices with payment / e-invoice / e-way status."""

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            lay = QtWidgets.QVBoxLayout(self)
            row = QtWidgets.QHBoxLayout()
            self.text = QtWidgets.QLineEdit()
            self.text.setPlaceholderText("Invoice no, customer name, mobile or item...")
            self.status = QtWidgets.QComboBox()
            self.status.addItems(["All payment status", "Unpaid", "Partly paid", "Paid"])
            self.use_dates = QtWidgets.QCheckBox("Date range")
            self.d_from = _date_edit(QtCore.QDate.currentDate().addMonths(-1))
            self.d_to = _date_edit()
            for d in (self.d_from, self.d_to):
                d.setEnabled(False)
            row.addWidget(self.text, 1)
            row.addWidget(self.status)
            row.addWidget(self.use_dates)
            row.addWidget(self.d_from)
            row.addWidget(QtWidgets.QLabel("to"))
            row.addWidget(self.d_to)
            lay.addLayout(row)
            self.table = _make_table(["Invoice No", "Date", "Customer", "Mobile", "Total", "Received", "Balance",
                                      "Status", "E-Invoice", "E-Way"], stretch=2)
            lay.addWidget(self.table, 1)
            self.info = QtWidgets.QLabel()
            lay.addWidget(self.info)
            br = QtWidgets.QHBoxLayout()
            self.b_open = _btn("Open / Edit", self.open_selected)
            self.b_dup = _btn("Duplicate", self.duplicate_selected, "secondary", "New invoice copied from this one")
            self.b_pdf = _btn("Export PDF", self.pdf_selected, "secondary")
            self.b_wa = _btn("WhatsApp", self.whatsapp_selected, "secondary")
            self.b_mail = _btn("E-mail", self.email_selected, "secondary")
            self.b_pay = _btn("Record Payment", self.pay_selected, "secondary")
            self.b_del = _btn("Delete", self.delete_selected, "danger")
            for b in (self.b_open, self.b_dup, self.b_pdf, self.b_wa, self.b_mail, self.b_pay):
                br.addWidget(b)
            br.addStretch()
            br.addWidget(self.b_del)
            lay.addLayout(br)
            self._timer = QtCore.QTimer(self)
            self._timer.setSingleShot(True)
            self._timer.setInterval(250)
            self._timer.timeout.connect(self.refresh)
            self.text.textChanged.connect(lambda _t: self._timer.start())
            self.status.currentIndexChanged.connect(lambda _i: self.refresh())
            self.use_dates.toggled.connect(self._toggle_dates)
            self.d_from.dateChanged.connect(lambda _d: self.refresh())
            self.d_to.dateChanged.connect(lambda _d: self.refresh())
            self.table.doubleClicked.connect(lambda _i: self.open_selected())

        def _toggle_dates(self, on):
            self.d_from.setEnabled(on)
            self.d_to.setEnabled(on)
            self.refresh()

        def refresh(self):
            df = dt = None
            if self.use_dates.isChecked():
                df, dt = self.d_from.date().toString("yyyy-MM-dd"), self.d_to.date().toString("yyyy-MM-dd")
            want = self.status.currentText()
            rows = []
            for rec in self.service.search_invoices(self.text.text(), df, dt):
                st = self.service.payment_status(rec["grand_total"], rec["paid"])
                if want in ("Unpaid", "Partly paid", "Paid") and st != want:
                    continue
                rows.append((rec, st))
            self.table.setRowCount(len(rows))
            for r, (rec, st) in enumerate(rows):
                bal = D("%.2f" % rec["grand_total"]) - D("%.2f" % rec["paid"])
                _put(self.table, r, 0, rec["invoice_no"], user=rec["id"])
                _put(self.table, r, 1, iso_to_display(rec["invoice_date"]))
                _put(self.table, r, 2, rec["customer"])
                _put(self.table, r, 3, rec["mobile"])
                _put(self.table, r, 4, fmt_money(rec["grand_total"]), True)
                _put(self.table, r, 5, fmt_money(rec["paid"]), True)
                _put(self.table, r, 6, fmt_money(bal), True)
                _put(self.table, r, 7, st, center=True)
                _put(self.table, r, 8, "IRN ✓" if rec["has_irn"] else "-", center=True)
                _put(self.table, r, 9, "EWB ✓" if rec["has_ewb"] else "-", center=True)
                color = {"Paid": "#1B7F3B", "Partly paid": "#B26A00", "Unpaid": "#C62828"}[st]
                self.table.item(r, 7).setForeground(QtGui.QColor(color))
            self.info.setText("%d invoice(s) found" % len(rows))

        def selected_id(self, quiet=False):
            r = self.table.currentRow()
            if r < 0:
                if not quiet:
                    _info(self, "Invoices", "Select an invoice from the list first.")
                return None
            return self.table.item(r, 0).data(Qt.UserRole)

        def open_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.open_invoice(i)

        def duplicate_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.duplicate_invoice(i)

        def pdf_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.export_pdf_for(i)

        def whatsapp_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.send_whatsapp(i)

        def email_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.send_email(i)

        def pay_selected(self):
            i = self.selected_id()
            if i is not None:
                self.win.record_payment(i)
                self.refresh()

        def delete_selected(self):
            i = self.selected_id()
            if i is None:
                return
            no = self.table.item(self.table.currentRow(), 0).text()
            if QtWidgets.QMessageBox.question(
                    self, "Delete invoice", "Permanently delete invoice %s?\nIts payments are deleted too. "
                    "This cannot be undone." % no, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                return
            try:
                self.service.delete_invoice(i)
            except ValidationError as exc:
                _warn(self, "Delete", _validation_text(exc))
                return
            self.win.invoice_deleted(i)
            self.refresh()

    class CustomersPanel(QtWidgets.QWidget):
        """Saved customer list with outstanding balances."""

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            self.mid = None
            lay = QtWidgets.QHBoxLayout(self)
            left = QtWidgets.QVBoxLayout()
            self.search = QtWidgets.QLineEdit()
            self.search.setPlaceholderText("Search name, mobile, GSTIN or city...")
            self.table = _make_table(["Customer", "City", "Mobile", "Billed", "Balance due"], stretch=0)
            left.addWidget(self.search)
            left.addWidget(self.table, 1)
            lay.addLayout(left, 3)
            box = QtWidgets.QGroupBox("Customer details")
            g = QtWidgets.QGridLayout(box)
            self.name = QtWidgets.QLineEdit()
            self.mobile = QtWidgets.QLineEdit()
            self.mobile.setMaxLength(15)
            self.email = QtWidgets.QLineEdit()
            self.gst = QtWidgets.QLineEdit()
            self.gst.setMaxLength(15)
            self.addr = QtWidgets.QPlainTextEdit()
            self.addr.setFixedHeight(60)
            self.city = QtWidgets.QLineEdit()
            self.pin = QtWidgets.QLineEdit()
            self.pin.setMaxLength(6)
            self.pin.setValidator(_regex_validator(r"^\d{0,6}$", self.pin))
            self.state = _state_combo()
            rows = (("Name *", self.name), ("Mobile", self.mobile), ("E-mail", self.email), ("GSTIN", self.gst),
                    ("Address", self.addr), ("City", self.city), ("PIN code", self.pin), ("State", self.state))
            for i, (lab, w) in enumerate(rows):
                g.addWidget(QtWidgets.QLabel(lab), i, 0, Qt.AlignTop if lab == "Address" else Qt.AlignVCenter)
                g.addWidget(w, i, 1)
            self.lbl_bal = QtWidgets.QLabel("")
            g.addWidget(self.lbl_bal, len(rows), 0, 1, 2)
            br = QtWidgets.QHBoxLayout()
            br.addWidget(_btn("Add Customer", self.add))
            br.addWidget(_btn("Update Selected", self.update_selected, "secondary"))
            br.addWidget(_btn("Clear", self.new, "secondary"))
            br.addWidget(_btn("Delete", self.delete, "danger"))
            g.addLayout(br, len(rows) + 1, 0, 1, 2)
            g.addWidget(_btn("Create invoice for this customer", self.invoice_for, "secondary"),
                        len(rows) + 2, 0, 1, 2)
            g.setRowStretch(len(rows) + 3, 1)
            lay.addWidget(box, 2)
            self.search.textChanged.connect(lambda _t: self.refresh())
            self.table.itemSelectionChanged.connect(self._selected)
            self.gst.textChanged.connect(self._gst_to_state)

        def _gst_to_state(self, t):
            code = state_from_gstin(t)
            if code and not _combo_code(self.state):
                _set_combo_code(self.state, code)

        def refresh(self):
            rows = self.service.master_customers(self.search.text())
            self.table.blockSignals(True)
            self.table.setRowCount(len(rows))
            for r, c in enumerate(rows):
                _put(self.table, r, 0, c["name"], user=c["id"])
                _put(self.table, r, 1, c["city"])
                _put(self.table, r, 2, c["mobile"])
                _put(self.table, r, 3, fmt_money(c["billed"]), True)
                _put(self.table, r, 4, fmt_money((c["billed"] or 0) - (c["paid"] or 0)), True)
            self.table.clearSelection()
            self.table.setCurrentCell(-1, -1)
            self.table.blockSignals(False)

        def _selected(self):
            r = self.table.currentRow()
            if r < 0:
                return
            rec = self.service.get_master_customer(self.table.item(r, 0).data(Qt.UserRole))
            if not rec:
                return
            self.mid = rec["id"]
            self.name.setText(rec["name"])
            self.mobile.setText(rec["mobile"])
            self.email.setText(rec["email"])
            self.gst.setText(rec["gst_no"])
            self.addr.setPlainText(rec["address"])
            self.city.setText(rec["city"])
            self.pin.setText(rec["pincode"])
            _set_combo_code(self.state, rec["state_code"])
            bal = self.service.customer_balance(rec["name"], rec["gst_no"], rec["id"])
            self.lbl_bal.setText("Outstanding balance: <b>Rs. %s</b>" % fmt_money(bal))

        def _record(self):
            return {"name": self.name.text(), "mobile": self.mobile.text(), "email": self.email.text(),
                    "gst": self.gst.text(), "address": self.addr.toPlainText(), "city": self.city.text(),
                    "pincode": self.pin.text(), "state_code": _combo_code(self.state)}

        def new(self):
            self.mid = None
            self.table.clearSelection()
            for w in (self.name, self.mobile, self.email, self.gst, self.city, self.pin):
                w.clear()
            self.addr.clear()
            _set_combo_code(self.state, "")
            self.lbl_bal.setText("")
            self.name.setFocus()

        def add(self):
            """Always creates a NEW customer, whatever is selected in the list."""
            try:
                self.service.save_master_customer(self._record(), None)
            except ValidationError as exc:
                _warn(self, "Please check", _validation_text(exc))
                return
            self.new()
            self.refresh()
            self.win.refresh_reference_data()
            self.win.statusBar().showMessage("Customer added. Form cleared for the next customer.", 5000)

        def update_selected(self):
            if self.mid is None:
                _info(self, "Customers", "Select a customer in the list first (or use Add Customer).")
                return
            try:
                self.service.save_master_customer(self._record(), self.mid)
            except ValidationError as exc:
                _warn(self, "Please check", _validation_text(exc))
                return
            self.refresh()
            self.win.refresh_reference_data()
            self.win.statusBar().showMessage("Customer updated.", 4000)

        save = update_selected

        def delete(self):
            if self.mid is None:
                _info(self, "Customers", "Select a customer first.")
                return
            if QtWidgets.QMessageBox.question(
                    self, "Delete customer", "Remove %s from the saved customer list?\nExisting invoices are not "
                    "affected." % self.name.text(), QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                self.service.delete_master_customer(self.mid)
                self.new()
                self.refresh()
                self.win.refresh_reference_data()

        def invoice_for(self):
            if self.mid is None:
                _info(self, "Customers", "Select a customer first.")
                return
            self.win.new_invoice_for(self.service.get_master_customer(self.mid))

    class PaymentsPanel(QtWidgets.QWidget):
        """Record payments and see what each customer still owes."""

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            lay = QtWidgets.QVBoxLayout(self)
            top = QtWidgets.QHBoxLayout()
            self.text = QtWidgets.QLineEdit()
            self.text.setPlaceholderText("Invoice no or customer...")
            self.only_due = QtWidgets.QCheckBox("Only invoices with balance due")
            self.only_due.setChecked(True)
            top.addWidget(self.text, 1)
            top.addWidget(self.only_due)
            lay.addLayout(top)
            self.table = _make_table(["Invoice No", "Date", "Customer", "Total", "Received", "Balance", "Status"],
                                     stretch=2)
            lay.addWidget(self.table, 2)
            self.lbl_due = QtWidgets.QLabel()
            lay.addWidget(self.lbl_due)
            box = QtWidgets.QGroupBox("Add payment to the selected invoice")
            f = QtWidgets.QHBoxLayout(box)
            self.d = _date_edit()
            self.amt = QtWidgets.QLineEdit()
            self.amt.setPlaceholderText("Amount")
            self.amt.setValidator(_regex_validator(r"^\d{0,9}(\.\d{0,2})?$", self.amt))
            self.mode = QtWidgets.QComboBox()
            self.mode.addItems(PAYMENT_MODES)
            self.ref = QtWidgets.QLineEdit()
            self.ref.setPlaceholderText("Reference")
            self.notes = QtWidgets.QLineEdit()
            self.notes.setPlaceholderText("Notes")
            for w in (self.d, self.amt, self.mode, self.ref, self.notes):
                f.addWidget(w)
            f.addWidget(_btn("Add Payment", self.add))
            f.addWidget(_btn("Full balance", self.fill_balance, "secondary"))
            lay.addWidget(box)
            lay.addWidget(QtWidgets.QLabel("<b>Payments received for the selected invoice</b>"))
            self.hist = _make_table(["Date", "Amount", "Mode", "Reference", "Notes"], stretch=4)
            lay.addWidget(self.hist, 1)
            lay.addWidget(_btn("Delete selected payment", self.delete_payment, "danger"), 0, Qt.AlignRight)
            self.text.textChanged.connect(lambda _t: self.refresh())
            self.only_due.toggled.connect(lambda _b: self.refresh())
            self.table.itemSelectionChanged.connect(self._show_history)

        def _id(self, quiet=False):
            r = self.table.currentRow()
            if r < 0:
                if not quiet:
                    _info(self, "Payments", "Select an invoice first.")
                return None
            return self.table.item(r, 0).data(Qt.UserRole)

        def refresh(self):
            keep = self._id(True)
            total_due = Decimal(0)
            rows = []
            for rec in self.service.search_invoices(self.text.text()):
                total = D("%.2f" % rec["grand_total"])
                paid = D("%.2f" % rec["paid"])
                if self.only_due.isChecked() and total - paid <= Decimal("0.004"):
                    continue
                rows.append((rec, total, paid))
                total_due += total - paid
            self.table.blockSignals(True)
            self.table.setRowCount(len(rows))
            sel = -1
            for r, (rec, total, paid) in enumerate(rows):
                _put(self.table, r, 0, rec["invoice_no"], user=rec["id"])
                _put(self.table, r, 1, iso_to_display(rec["invoice_date"]))
                _put(self.table, r, 2, rec["customer"])
                _put(self.table, r, 3, fmt_money(total), True)
                _put(self.table, r, 4, fmt_money(paid), True)
                _put(self.table, r, 5, fmt_money(total - paid), True)
                _put(self.table, r, 6, self.service.payment_status(total, paid), center=True)
                if rec["id"] == keep:
                    sel = r
            self.table.blockSignals(False)
            if sel >= 0:
                self.table.selectRow(sel)
            self.lbl_due.setText("Total balance due in the list: <b>Rs. %s</b>" % fmt_money(total_due))
            self._show_history()

        def _show_history(self):
            i = self._id(True)
            pays = self.service.list_payments(i) if i is not None else []
            self.hist.setRowCount(len(pays))
            for r, p in enumerate(pays):
                _put(self.hist, r, 0, iso_to_display(p["pay_date"]), user=p["id"])
                _put(self.hist, r, 1, fmt_money(p["amount"]), True)
                _put(self.hist, r, 2, p["mode"])
                _put(self.hist, r, 3, p["reference"])
                _put(self.hist, r, 4, p["notes"])

        def fill_balance(self):
            i = self._id()
            if i is not None:
                info = self.service.invoice_payment_info(i)
                self.amt.setText(fmt_num(info["balance"], 2) if info["balance"] > 0 else "")

        def add(self):
            i = self._id()
            if i is None:
                return
            try:
                self.service.add_payment(i, self.d.date().toString("yyyy-MM-dd"), self.amt.text(),
                                         self.mode.currentText(), self.ref.text(), self.notes.text())
            except ValidationError as exc:
                _warn(self, "Please check", _validation_text(exc))
                return
            for w in (self.amt, self.ref, self.notes):
                w.clear()
            self.refresh()
            self.win.statusBar().showMessage("Payment recorded.", 4000)

        def delete_payment(self):
            r = self.hist.currentRow()
            if r < 0:
                _info(self, "Payments", "Select a payment in the lower list first.")
                return
            if QtWidgets.QMessageBox.question(
                    self, "Delete payment", "Delete the selected payment?", QtWidgets.QMessageBox.Yes |
                    QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                self.service.delete_payment(self.hist.item(r, 0).data(Qt.UserRole))
                self.refresh()

    class ItemsPanel(QtWidgets.QWidget):
        """Item master: code, description, HSN, default rate / GST and the rate drop-down list."""

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            lay = QtWidgets.QVBoxLayout(self)
            top = QtWidgets.QHBoxLayout()
            self.filter = QtWidgets.QLineEdit()
            self.filter.setPlaceholderText("Filter by code or description...")
            self.count = QtWidgets.QLabel()
            top.addWidget(self.filter, 1)
            top.addWidget(self.count)
            lay.addLayout(top)
            self.table = QtWidgets.QTableWidget(0, 6)
            self.table.setHorizontalHeaderLabels(["Item Code", "Item Description", "HSN", "Default Rate",
                                                  "Default GST %", "Rate List (drop-down), e.g. 100, 150, 220"])
            hh = self.table.horizontalHeader()
            hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
            hh.setSectionResizeMode(5, QtWidgets.QHeaderView.Stretch)
            for c, w in ((0, 90), (2, 80), (3, 100), (4, 110)):
                self.table.setColumnWidth(c, w)
            self.table.setAlternatingRowColors(True)
            lay.addWidget(self.table, 1)
            lay.addWidget(QtWidgets.QLabel("Leave the code blank for a new item - the next code (e.g. IT0361) is "
                                           "given automatically. Blank HSN uses the default HSN from Settings."))
            row = QtWidgets.QHBoxLayout()
            row.addWidget(_btn("Add Item", self.add))
            row.addWidget(_btn("Delete Selected", self.delete, "danger"))
            row.addWidget(_btn("Import from Excel/CSV...", self.import_file, "secondary"))
            row.addWidget(_btn("Set HSN for all...", self.set_hsn_all, "secondary"))
            row.addStretch()
            row.addWidget(_btn("Discard changes", self.refresh, "secondary"))
            row.addWidget(_btn("Save Items", self.save))
            lay.addLayout(row)
            self.filter.textChanged.connect(self._apply_filter)

        def refresh(self):
            self.table.setRowCount(0)
            for d in self.service.list_items():
                self._append(d["code"], d["name"], d["hsn"], d["default_rate"], d["default_gst"], d["rate_list"])
            self._apply_filter()

        def _append(self, code="", name="", hsn="", rate=None, gst=None, rates=None):
            r = self.table.rowCount()
            self.table.insertRow(r)
            vals = (code or "", name, hsn or "", "" if not rate else fmt_num(D("%.2f" % rate), 2),
                    "" if gst is None else fmt_num(gst, 2), rates or "")
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QtWidgets.QTableWidgetItem(v))
            return r

        def _apply_filter(self):
            t = self.filter.text().strip().lower()
            shown = 0
            for r in range(self.table.rowCount()):
                hay = " ".join((self.table.item(r, c).text().lower() if self.table.item(r, c) else "")
                               for c in (0, 1))
                vis = (not t) or (t in hay)
                self.table.setRowHidden(r, not vis)
                shown += vis
            self.count.setText("%d of %d" % (shown, self.table.rowCount()))

        def add(self):
            self.filter.clear()
            r = self._append("", "", self.service.get_settings()["default_hsn"])
            self.table.scrollToBottom()
            self.table.setCurrentCell(r, 1)
            self.table.editItem(self.table.item(r, 1))

        def delete(self):
            r = self.table.currentRow()
            if r >= 0:
                self.table.removeRow(r)
                self._apply_filter()

        def set_hsn_all(self):
            text, ok = QtWidgets.QInputDialog.getText(self, "Set HSN", "HSN code for every item (4 to 8 digits):",
                                                      text=self.service.get_settings()["default_hsn"])
            if not ok:
                return
            if not HSN_RE.match(text.strip()):
                _warn(self, "HSN", "HSN must be 4 to 8 digits.")
                return
            for r in range(self.table.rowCount()):
                self.table.item(r, 2).setText(text.strip())

        def import_file(self):
            fn, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Import items", "", "Excel / CSV / Text (*.xlsx *.xlsm *.csv *.txt)")
            if not fn:
                return
            try:
                rows = read_item_rows_from_file(fn)
            except Exception as exc:
                _warn(self, "Import", "Could not read the file:\n%s" % exc)
                return
            index = {self.table.item(r, 1).text().strip().lower(): r for r in range(self.table.rowCount())
                     if self.table.item(r, 1)}
            hsn = self.service.get_settings()["default_hsn"]
            new = updated = 0
            for name, rates in rows:
                try:
                    rl = parse_rate_list(rates)[0] if rates else ""
                except ValueError:
                    rl = ""
                r = index.get(name.lower())
                if r is None:
                    index[name.lower()] = self._append("", name, hsn, None, None, rl)
                    new += 1
                elif rl and self.table.item(r, 5).text().strip() != rl:
                    self.table.item(r, 5).setText(rl)
                    updated += 1
            self._apply_filter()
            _info(self, "Import", "%d new item(s) added, %d rate list(s) updated.\n"
                  "Click Save Items to keep the changes." % (new, updated))

        def save(self):
            rows = []
            for r in range(self.table.rowCount()):
                g = lambda c: (self.table.item(r, c).text().strip() if self.table.item(r, c) else "")
                rows.append((g(1), g(3), g(4), g(5), g(0), g(2)))
            try:
                self.service.save_items(rows)
            except ValidationError as exc:
                _warn(self, "Please check", "\n".join(exc.messages[:10]))
                return
            self.refresh()
            self.win.refresh_reference_data()
            self.win.statusBar().showMessage("Item list saved.", 5000)

    CHART_COLORS = ["#1F4E9C", "#E67E22", "#2E9E6B", "#C62828", "#8E44AD", "#16A5C0", "#7F8C8D", "#D4AC0D"]

    class ChartCanvas(QtWidgets.QWidget):
        """Small self-drawn chart: kind = 'line', 'bar', 'hbar' or 'pie'. data = [(label, value), ...]."""

        def __init__(self, title, kind, parent=None):
            super().__init__(parent)
            self.title, self.kind, self.data = title, kind, []
            self.setMinimumSize(300, 230)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

        def set_data(self, data):
            self.data = [(str(a), float(b)) for a, b in data]
            self.update()

        @staticmethod
        def _nice_max(v):
            if v <= 0:
                return 1.0
            import math
            p = 10 ** math.floor(math.log10(v))
            for m in (1, 2, 2.5, 5, 10):
                if v <= m * p:
                    return m * p
            return 10 * p

        @staticmethod
        def _short_money(v):
            a = abs(v)
            if a >= 1e7:
                return "%.1fCr" % (v / 1e7)
            if a >= 1e5:
                return "%.1fL" % (v / 1e5)
            if a >= 1e3:
                return "%.0fK" % (v / 1e3) if a >= 1e4 else "%.1fK" % (v / 1e3)
            return "%.0f" % v

        def paintEvent(self, _e):
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            rect = self.rect().adjusted(1, 1, -1, -1)
            p.setPen(QtGui.QPen(QtGui.QColor("#D5DEF0")))
            p.setBrush(QtGui.QColor("#FFFFFF"))
            p.drawRoundedRect(rect, 8, 8)
            f = p.font()
            f.setBold(True)
            f.setPointSize(10)
            p.setFont(f)
            p.setPen(QtGui.QColor("#1F4E9C"))
            p.drawText(rect.adjusted(12, 8, -12, 0), Qt.AlignLeft | Qt.AlignTop, self.title)
            f.setBold(False)
            f.setPointSize(8)
            p.setFont(f)
            body = rect.adjusted(12, 32, -12, -10)
            if not self.data or all(v <= 0 for _l, v in self.data):
                p.setPen(QtGui.QColor("#888888"))
                p.drawText(body, Qt.AlignCenter, "No data for this period")
                return
            {"line": self._line, "bar": self._bar, "hbar": self._hbar, "pie": self._pie}[self.kind](p, body)

        def _axes(self, p, area, vmax):
            p.setPen(QtGui.QPen(QtGui.QColor("#E3E8F2")))
            for i in range(5):
                y = area.bottom() - area.height() * i / 4
                p.drawLine(area.left(), int(y), area.right(), int(y))
                p.setPen(QtGui.QColor("#666666"))
                p.drawText(QtCore.QRectF(area.left() - 42, y - 8, 38, 16), Qt.AlignRight | Qt.AlignVCenter,
                           self._short_money(vmax * i / 4))
                p.setPen(QtGui.QPen(QtGui.QColor("#E3E8F2")))

        def _plot_area(self, body):
            return QtCore.QRect(body.left() + 44, body.top() + 4, body.width() - 50, body.height() - 30)

        def _label_x(self, p, area, i, n, text):
            step = max(1, n // 8)
            if i % step == 0:
                x = area.left() + (i + 0.5) * area.width() / n
                p.setPen(QtGui.QColor("#555555"))
                p.drawText(QtCore.QRectF(x - 30, area.bottom() + 4, 60, 16), Qt.AlignCenter, text)

        def _line(self, p, body):
            area = self._plot_area(body)
            vmax = self._nice_max(max(v for _l, v in self.data))
            self._axes(p, area, vmax)
            n = len(self.data)
            pts = [QtCore.QPointF(area.left() + (i + 0.5) * area.width() / n,
                                  area.bottom() - area.height() * v / vmax) for i, (_l, v) in enumerate(self.data)]
            col = QtGui.QColor(CHART_COLORS[0])
            if n > 1:
                poly = QtGui.QPolygonF(pts + [QtCore.QPointF(pts[-1].x(), area.bottom()),
                                              QtCore.QPointF(pts[0].x(), area.bottom())])
                fill = QtGui.QColor(col)
                fill.setAlpha(40)
                p.setPen(Qt.NoPen)
                p.setBrush(fill)
                p.drawPolygon(poly)
                p.setPen(QtGui.QPen(col, 2))
                p.drawPolyline(QtGui.QPolygonF(pts))
            p.setBrush(col)
            p.setPen(QtGui.QPen(col))
            for pt in pts:
                p.drawEllipse(pt, 3, 3)
            for i, (l, _v) in enumerate(self.data):
                self._label_x(p, area, i, n, l)

        def _bar(self, p, area_body):
            area = self._plot_area(area_body)
            vmax = self._nice_max(max(v for _l, v in self.data))
            self._axes(p, area, vmax)
            n = len(self.data)
            w = area.width() / n
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(CHART_COLORS[0]))
            for i, (l, v) in enumerate(self.data):
                h = area.height() * v / vmax
                p.drawRoundedRect(QtCore.QRectF(area.left() + i * w + w * 0.18, area.bottom() - h, w * 0.64, h), 2, 2)
                self._label_x(p, area, i, n, l)

        def _hbar(self, p, body):
            n = len(self.data)
            label_w = min(130, int(body.width() * 0.38))
            area = QtCore.QRect(body.left() + label_w, body.top(), body.width() - label_w - 54, body.height())
            vmax = max(v for _l, v in self.data) or 1
            rowh = area.height() / max(n, 1)
            fm = p.fontMetrics()
            for i, (l, v) in enumerate(self.data):
                y = area.top() + i * rowh
                p.setPen(QtGui.QColor("#333333"))
                p.drawText(QtCore.QRectF(body.left(), y, label_w - 6, rowh), Qt.AlignRight | Qt.AlignVCenter,
                           fm.elidedText(l, Qt.ElideRight, label_w - 8))
                w = area.width() * v / vmax
                p.setPen(Qt.NoPen)
                p.setBrush(QtGui.QColor(CHART_COLORS[0]))
                p.drawRoundedRect(QtCore.QRectF(area.left(), y + rowh * 0.2, w, rowh * 0.6), 2, 2)
                p.setPen(QtGui.QColor("#555555"))
                p.drawText(QtCore.QRectF(area.left() + w + 4, y, 52, rowh), Qt.AlignLeft | Qt.AlignVCenter,
                           self._short_money(v))

        def _pie(self, p, body):
            data = [(l, v) for l, v in self.data if v > 0]
            total = sum(v for _l, v in data)
            d = min(body.height(), body.width() // 2) - 4
            box = QtCore.QRectF(body.left() + 4, body.top() + (body.height() - d) / 2, d, d)
            ang = 90 * 16
            for i, (_l, v) in enumerate(data):
                span = -int(round(360 * 16 * v / total))
                p.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 1.5))
                p.setBrush(QtGui.QColor(CHART_COLORS[i % len(CHART_COLORS)]))
                p.drawPie(box, ang, span)
                ang += span
            p.setBrush(QtGui.QColor("#FFFFFF"))          # donut hole
            p.setPen(Qt.NoPen)
            p.drawEllipse(box.center(), d * 0.22, d * 0.22)
            x, y = box.right() + 14, body.top() + 6
            fm = p.fontMetrics()
            for i, (l, v) in enumerate(data[:8]):
                p.setBrush(QtGui.QColor(CHART_COLORS[i % len(CHART_COLORS)]))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(QtCore.QRectF(x, y + 2, 10, 10), 2, 2)
                p.setPen(QtGui.QColor("#333333"))
                txt = "%s  %.0f%%" % (l, 100 * v / total)
                p.drawText(QtCore.QRectF(x + 15, y - 1, body.right() - x - 15, 16), Qt.AlignLeft | Qt.AlignVCenter,
                           fm.elidedText(txt, Qt.ElideRight, int(body.right() - x - 15)))
                y += 20

    class KpiCard(QtWidgets.QFrame):
        def __init__(self, title, accent="#1F4E9C"):
            super().__init__()
            self.setObjectName("kpi")
            self.setStyleSheet("QFrame#kpi{background:#F6F9FE;border:1px solid #D5DEF0;border-left:5px solid %s;"
                               "border-radius:8px;}" % accent)
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(12, 8, 12, 8)
            lay.setSpacing(2)
            self.lt = QtWidgets.QLabel(title)
            self.lt.setStyleSheet("color:#556; font-size:9pt; border:none;")
            self.lv = QtWidgets.QLabel("-")
            self.lv.setStyleSheet("color:%s; font-size:15pt; font-weight:700; border:none;" % accent)
            lay.addWidget(self.lt)
            lay.addWidget(self.lv)

        def set_value(self, text):
            self.lv.setText(text)

    class ReportsPanel(QtWidgets.QWidget):
        PERIODS = ("Today", "This month", "Last month", "This financial year", "All time", "Custom dates")

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            lay = QtWidgets.QVBoxLayout(self)
            row = QtWidgets.QHBoxLayout()
            self.kind = QtWidgets.QComboBox()
            for k, label in BillingService.REPORTS:
                self.kind.addItem(label, k)
            self.period = QtWidgets.QComboBox()
            self.period.addItems(self.PERIODS)
            self.period.setCurrentText("This month")
            self.d_from = _date_edit()
            self.d_to = _date_edit()
            row.addWidget(QtWidgets.QLabel("Period"))
            row.addWidget(self.period)
            row.addWidget(self.d_from)
            row.addWidget(QtWidgets.QLabel("to"))
            row.addWidget(self.d_to)
            row.addWidget(_btn("Show", self.run))
            row.addStretch()
            row.addWidget(_btn("Download Excel", self.export_xlsx))
            row.addWidget(_btn("Download PDF", self.export_pdf))
            row.addWidget(_btn("CSV", self.export, "secondary", "Plain CSV of the selected report table"))
            lay.addLayout(row)
            self.tabs = QtWidgets.QTabWidget()
            lay.addWidget(self.tabs, 1)
            # ---- dashboard tab
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            inner = QtWidgets.QWidget()
            scroll.setWidget(inner)
            dl = QtWidgets.QVBoxLayout(inner)
            kg = QtWidgets.QGridLayout()
            self.cards = {}
            specs = (("sales", "Total sales", "#1F4E9C"), ("invoices", "Invoices", "#1F4E9C"),
                     ("gst", "GST collected", "#E67E22"), ("received", "Received", "#2E9E6B"),
                     ("outstanding", "Outstanding", "#C62828"), ("average", "Average invoice", "#1F4E9C"),
                     ("discount", "Discount given", "#8E44AD"), ("customers", "Customers billed", "#16A5C0"))
            for i, (key, title, col) in enumerate(specs):
                self.cards[key] = KpiCard(title, col)
                kg.addWidget(self.cards[key], i // 4, i % 4)
            dl.addLayout(kg)
            self.ch_trend = ChartCanvas("Sales trend", "line")
            self.ch_items = ChartCanvas("Top items by sales", "hbar")
            self.ch_cust = ChartCanvas("Top customers by sales", "hbar")
            self.ch_gst = ChartCanvas("GST by rate", "pie")
            self.ch_status = ChartCanvas("Payment status", "pie")
            self.ch_split = ChartCanvas("B2B vs B2C", "pie")
            self.ch_trend.setMinimumHeight(250)
            dl.addWidget(self.ch_trend)
            r2 = QtWidgets.QHBoxLayout()
            r2.addWidget(self.ch_items)
            r2.addWidget(self.ch_cust)
            dl.addLayout(r2)
            r3 = QtWidgets.QHBoxLayout()
            for c in (self.ch_gst, self.ch_status, self.ch_split):
                r3.addWidget(c)
            dl.addLayout(r3)
            self.tabs.addTab(scroll, "Dashboard")
            # ---- detailed report tab
            det = QtWidgets.QWidget()
            dv = QtWidgets.QVBoxLayout(det)
            top = QtWidgets.QHBoxLayout()
            top.addWidget(QtWidgets.QLabel("Report"))
            top.addWidget(self.kind)
            top.addStretch()
            dv.addLayout(top)
            self.table = _make_table([""], stretch=None)
            dv.addWidget(self.table, 1)
            self.lbl = QtWidgets.QLabel()
            dv.addWidget(self.lbl)
            self.tabs.addTab(det, "Detailed report")
            self.period.currentIndexChanged.connect(self._period_changed)
            self.kind.currentIndexChanged.connect(lambda _i: self.run())
            self._period_changed()

        def _range(self):
            today = date.today()
            p = self.period.currentText()
            if p == "Today":
                return today, today
            if p == "This month":
                return today.replace(day=1), today
            if p == "Last month":
                last = today.replace(day=1) - timedelta(days=1)
                return last.replace(day=1), last
            if p == "This financial year":
                y = today.year if today.month >= 4 else today.year - 1
                return date(y, 4, 1), date(y + 1, 3, 31)
            if p == "All time":
                return date(2000, 1, 1), date(2100, 12, 31)
            return self.d_from.date().toPython(), self.d_to.date().toPython()

        def _period_changed(self):
            custom = self.period.currentText() == "Custom dates"
            self.d_from.setEnabled(custom)
            self.d_to.setEnabled(custom)
            if not custom:
                a, b = self._range()
                self.d_from.setDate(QtCore.QDate(a.year, a.month, a.day))
                self.d_to.setDate(QtCore.QDate(b.year, b.month, b.day))
            self.run()

        def refresh(self):
            self.run()

        def _fill_dashboard(self, a, b):
            d = self.service.dashboard(a.isoformat(), b.isoformat())
            k = d["kpis"]
            m = lambda v: "Rs. " + fmt_money(D("%.2f" % v))
            for key in ("sales", "gst", "received", "outstanding", "average", "discount"):
                self.cards[key].set_value(m(k[key]))
            self.cards["invoices"].set_value(str(k["invoices"]))
            self.cards["customers"].set_value(str(k["customers"]))
            self.ch_trend.title = "Sales trend (%s)" % ("daily" if d["trend_kind"] == "daily" else "monthly")
            self.ch_trend.set_data(d["trend"])
            self.ch_items.set_data(d["top_items"])
            self.ch_cust.set_data(d["top_customers"])
            self.ch_gst.set_data(d["gst_split"])
            self.ch_status.set_data([(x, y) for x, y, _n in d["status"]])
            self.ch_split.set_data(d["b2b_b2c"])

        def _ask_dest(self, ext, label):
            a, b = self._range()
            kind = self.kind.currentData()
            suggested = os.path.join(self.service.paths.export_dir, "report_%s_%s.%s" % (
                kind, datetime.now().strftime("%Y%m%d"), ext))
            fn, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save report", suggested, "%s (*.%s)" % (label, ext))
            return (fn, a, b, kind) if fn else None

        def _export_with(self, ext, label, fn_name):
            got = self._ask_dest(ext, label)
            if not got:
                return
            fn, a, b, kind = got
            try:
                path = getattr(self.service, fn_name)(kind, a.isoformat(), b.isoformat(), fn)
            except ValidationError as exc:
                _warn(self, "Report", _validation_text(exc))
                return
            except OSError as exc:
                _warn(self, "Report", "Could not save the file:\n%s" % exc)
                return
            self.win.statusBar().showMessage("Report saved: " + path, 8000)
            self.win._open_url(QtCore.QUrl.fromLocalFile(path))

        def export_xlsx(self):
            self._export_with("xlsx", "Excel workbook", "export_report_xlsx")

        def export_pdf(self):
            self._export_with("pdf", "PDF", "export_report_pdf")

        def run(self):
            a, b = self._range()
            self._fill_dashboard(a, b)
            head, rows, tot = self.service.report(self.kind.currentData(), a.isoformat(), b.isoformat())
            self.table.setColumnCount(len(head))
            self.table.setHorizontalHeaderLabels(head)
            data = rows + ([tot] if tot else [])
            self.table.setRowCount(len(data))
            for r, vals in enumerate(data):
                for c, v in enumerate(vals):
                    right = bool(re.match(r"^-?[\d,]+(\.\d+)?$", v)) and c > 0
                    _put(self.table, r, c, v, right)
                    if tot and r == len(data) - 1:
                        f = self.table.item(r, c).font()
                        f.setBold(True)
                        self.table.item(r, c).setFont(f)
            hh = self.table.horizontalHeader()
            for c in range(len(head)):
                hh.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeToContents)
            hh.setStretchLastSection(True)
            self.lbl.setText("%d row(s) from %s to %s" % (len(rows), iso_to_display(a.isoformat()),
                                                         iso_to_display(b.isoformat())))

        def export(self):
            a, b = self._range()
            kind = self.kind.currentData()
            suggested = os.path.join(self.service.paths.export_dir, "report_%s_%s.csv" % (
                kind, datetime.now().strftime("%Y%m%d")))
            fn, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export report", suggested, "CSV (*.csv)")
            if not fn:
                return
            try:
                path = self.service.export_report_csv(kind, a.isoformat(), b.isoformat(), fn)
            except OSError as exc:
                _warn(self, "Export", "Could not write the file:\n%s" % exc)
                return
            _info(self, "Export", "Saved to:\n%s\n\nOpen it with Excel." % path)

    class _InvoicePickerPanel(QtWidgets.QWidget):
        """Shared base for the E-Invoice and E-Way Bill tabs: a multi-select invoice list."""
        COLUMNS = []

        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            self.outer = QtWidgets.QVBoxLayout(self)
            self.help = QtWidgets.QLabel()
            self.help.setWordWrap(True)
            self.help.setStyleSheet("background:#EEF3FB;border:1px solid #C9D6EE;border-radius:4px;padding:8px;")
            self.outer.addWidget(self.help)
            top = QtWidgets.QHBoxLayout()
            self.text = QtWidgets.QLineEdit()
            self.text.setPlaceholderText("Invoice no or customer...")
            top.addWidget(self.text, 1)
            self.filter_box = QtWidgets.QCheckBox()
            top.addWidget(self.filter_box)
            self.outer.addLayout(top)
            self.table = _make_table(self.COLUMNS, stretch=2, multi=True)
            self.outer.addWidget(self.table, 2)
            self.text.textChanged.connect(lambda _t: self.refresh())
            self.filter_box.toggled.connect(lambda _b: self.refresh())
            self.table.itemSelectionChanged.connect(self._on_select)

        def selected_ids(self):
            ids = []
            for idx in self.table.selectionModel().selectedRows():
                ids.append(self.table.item(idx.row(), 0).data(Qt.UserRole))
            return ids

        def _first_id(self):
            ids = self.selected_ids()
            return ids[0] if ids else None

        def _on_select(self):
            pass

        def _open_exports(self):
            self.win._open_url(QtCore.QUrl.fromLocalFile(self.service.paths.export_dir))

        def _exported(self, path, what):
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle("File created")
            box.setText("%s saved to:\n%s" % (what, path))
            b = box.addButton("Open folder", QtWidgets.QMessageBox.AcceptRole)
            box.addButton(QtWidgets.QMessageBox.Close)
            box.exec()
            if box.clickedButton() is b:
                self._open_exports()

    class EInvoicePanel(_InvoicePickerPanel):
        COLUMNS = ["Invoice No", "Date", "Customer", "Customer GSTIN", "Total", "Ready?", "IRN"]

        def __init__(self, win):
            super().__init__(win)
            self.help.setText(
                "<b>How e-invoicing works here.</b> 1) Select invoices and click <b>Export e-invoice JSON</b>. "
                "2) Upload that file on the GST e-invoice portal (IRP) - bulk generation. 3) Copy the IRN, Ack No, "
                "Ack Date and signed QR from the portal's reply into <b>Record IRN</b> below. The IRN and QR are then "
                "printed on the invoice. <br><i>This app does not connect to the GST portal itself, and e-invoicing "
                "is compulsory only above the turnover limit set by the government - check with your CA.</i>")
            self.filter_box.setText("Only invoices without IRN")
            self.filter_box.blockSignals(True)
            self.filter_box.setChecked(True)
            self.filter_box.blockSignals(False)
            self.lbl_ready = QtWidgets.QLabel()
            self.lbl_ready.setWordWrap(True)
            self.outer.addWidget(self.lbl_ready)
            box = QtWidgets.QGroupBox("IRN details for the selected invoice (from the portal)")
            g = QtWidgets.QGridLayout(box)
            self.irn = QtWidgets.QLineEdit()
            self.irn.setPlaceholderText("64-character IRN")
            self.ack_no = QtWidgets.QLineEdit()
            self.ack_date = QtWidgets.QLineEdit()
            self.ack_date.setPlaceholderText("e.g. 2026-04-15 10:30:00")
            self.qr = QtWidgets.QPlainTextEdit()
            self.qr.setPlaceholderText("Signed QR code text (optional - needed to print the QR)")
            self.qr.setFixedHeight(54)
            g.addWidget(QtWidgets.QLabel("IRN"), 0, 0)
            g.addWidget(self.irn, 0, 1, 1, 3)
            g.addWidget(QtWidgets.QLabel("Ack No"), 1, 0)
            g.addWidget(self.ack_no, 1, 1)
            g.addWidget(QtWidgets.QLabel("Ack Date"), 1, 2)
            g.addWidget(self.ack_date, 1, 3)
            g.addWidget(QtWidgets.QLabel("Signed QR"), 2, 0, Qt.AlignTop)
            g.addWidget(self.qr, 2, 1, 1, 3)
            self.outer.addWidget(box)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(_btn("Export e-invoice JSON", self.export))
            row.addWidget(_btn("Check readiness", self.check, "secondary"))
            row.addStretch()
            row.addWidget(_btn("Record IRN", self.record))
            row.addWidget(_btn("Clear IRN record", self.clear, "danger"))
            self.outer.addLayout(row)

        def refresh(self):
            only_new = self.filter_box.isChecked()
            rows = []
            for rec in self.service.search_invoices(self.text.text()):
                if only_new and rec["has_irn"]:
                    continue
                rows.append(rec)
            self.table.setRowCount(len(rows))
            for r, rec in enumerate(rows):
                gst = self.service.db.invoice_get(rec["id"])["header"]["c_gst"]
                errs = self.service.einvoice_readiness(rec["id"])
                _put(self.table, r, 0, rec["invoice_no"], user=rec["id"])
                _put(self.table, r, 1, iso_to_display(rec["invoice_date"]))
                _put(self.table, r, 2, rec["customer"])
                _put(self.table, r, 3, gst or "-")
                _put(self.table, r, 4, fmt_money(rec["grand_total"]), True)
                _put(self.table, r, 5, "Yes" if not errs else "No (%d)" % len(errs), center=True)
                _put(self.table, r, 6, "IRN ✓" if rec["has_irn"] else "-", center=True)
                self.table.item(r, 5).setForeground(QtGui.QColor("#1B7F3B" if not errs else "#C62828"))
            self._on_select()

        def _on_select(self):
            i = self._first_id()
            if i is None:
                self.lbl_ready.setText("")
                return
            rec = self.service.get_einvoice(i)
            self.irn.setText(rec["irn"] if rec else "")
            self.ack_no.setText(rec["ack_no"] if rec else "")
            self.ack_date.setText(rec["ack_date"] if rec else "")
            self.qr.setPlainText(rec["signed_qr"] if rec else "")
            errs = self.service.einvoice_readiness(i)
            self.lbl_ready.setText("<span style='color:#1B7F3B;'>Ready for e-invoice upload.</span>" if not errs else
                                   "<span style='color:#C62828;'><b>Fix before export:</b><br>%s</span>" %
                                   "<br>".join("• " + html.escape(e) for e in errs))

        def check(self):
            ids = self.selected_ids()
            if not ids:
                _info(self, "E-Invoice", "Select one or more invoices first.")
                return
            bad = []
            for i in ids:
                no = self.service.db.invoice_get(i)["header"]["invoice_no"]
                bad += ["%s: %s" % (no, e) for e in self.service.einvoice_readiness(i)]
            _info(self, "Readiness", "All selected invoices are ready." if not bad else "\n".join(bad[:25]))

        def export(self):
            ids = self.selected_ids()
            if not ids:
                _info(self, "E-Invoice", "Select one or more invoices first (Ctrl+click for several).")
                return
            try:
                path = self.service.export_einvoice_json(ids)
            except ValidationError as exc:
                _warn(self, "Cannot export yet", _validation_text(exc, 20))
                return
            self._exported(path, "E-invoice JSON for %d invoice(s)" % len(ids))

        def record(self):
            i = self._first_id()
            if i is None:
                _info(self, "E-Invoice", "Select an invoice first.")
                return
            try:
                self.service.save_einvoice(i, self.irn.text(), self.ack_no.text(), self.ack_date.text(),
                                           self.qr.toPlainText())
            except ValidationError as exc:
                _warn(self, "IRN", _validation_text(exc))
                return
            self.refresh()
            self.win.invoice_changed_elsewhere(i)
            self.win.statusBar().showMessage("IRN recorded. It will now print on the invoice.", 6000)

        def clear(self):
            i = self._first_id()
            if i is None:
                _info(self, "E-Invoice", "Select an invoice first.")
                return
            if QtWidgets.QMessageBox.question(
                    self, "Clear IRN record", "Remove the recorded IRN from this invoice?\n(Do this only if the IRN "
                    "was cancelled on the portal.)", QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                self.service.clear_einvoice(i)
                self.refresh()
                self.win.invoice_changed_elsewhere(i)

    class EWayPanel(_InvoicePickerPanel):
        COLUMNS = ["Invoice No", "Date", "Customer", "Total", "E-way needed?", "E-Way Bill No"]
        MODES = (("1", "Road"), ("2", "Rail"), ("3", "Air"), ("4", "Ship"))

        def __init__(self, win):
            super().__init__(win)
            self.help.setText(
                "<b>How e-way bills work here.</b> Enter the transport details for an invoice, click <b>Save "
                "details</b>, then <b>Export e-way bill JSON</b> and upload it on the e-way bill portal (bulk "
                "generation). Type the e-way bill number it returns into the box below so it prints on the "
                "invoice. <br><i>An e-way bill is normally needed when the value of goods moved is above the limit "
                "(Rs. 50,000 unless your state differs - change it in Settings). This app does not connect to the "
                "portal itself.</i>")
            self.filter_box.setText("Only invoices without e-way bill")
            self.filter_box.setChecked(False)
            box = QtWidgets.QGroupBox("Transport details for the selected invoice")
            g = QtWidgets.QGridLayout(box)
            self.mode = QtWidgets.QComboBox()
            for code, lab in self.MODES:
                self.mode.addItem(lab, code)
            self.distance = QtWidgets.QLineEdit()
            self.distance.setPlaceholderText("km")
            self.distance.setValidator(_regex_validator(r"^\d{0,4}$", self.distance))
            self.vehicle = QtWidgets.QLineEdit()
            self.vehicle.setPlaceholderText("e.g. MH12AB1234")
            self.vtype = QtWidgets.QComboBox()
            self.vtype.addItem("Regular", "R")
            self.vtype.addItem("Over dimensional cargo", "O")
            self.tname = QtWidgets.QLineEdit()
            self.tid = QtWidgets.QLineEdit()
            self.tid.setMaxLength(15)
            self.tid.setPlaceholderText("Transporter GSTIN (optional)")
            self.tdoc = QtWidgets.QLineEdit()
            self.tdoc.setPlaceholderText("LR / RR / airway bill no")
            self.tdate = QtWidgets.QLineEdit()
            self.tdate.setPlaceholderText("dd/mm/yyyy")
            self.ewb = QtWidgets.QLineEdit()
            self.ewb.setPlaceholderText("12-digit e-way bill no")
            self.ewb.setMaxLength(12)
            self.ewb_date = QtWidgets.QLineEdit()
            self.ewb_date.setPlaceholderText("Generated on")
            self.valid = QtWidgets.QLineEdit()
            self.valid.setPlaceholderText("Valid up to")
            fields = (("Mode", self.mode), ("Distance (km)", self.distance), ("Vehicle no", self.vehicle),
                      ("Vehicle type", self.vtype), ("Transporter name", self.tname), ("Transporter ID", self.tid),
                      ("Transport doc no", self.tdoc), ("Transport doc date", self.tdate),
                      ("E-way bill no", self.ewb), ("Generated on", self.ewb_date), ("Valid up to", self.valid))
            for i, (lab, w) in enumerate(fields):
                g.addWidget(QtWidgets.QLabel(lab), i // 2, (i % 2) * 2)
                g.addWidget(w, i // 2, (i % 2) * 2 + 1)
            self.outer.addWidget(box)
            self.lbl_ready = QtWidgets.QLabel()
            self.lbl_ready.setWordWrap(True)
            self.outer.addWidget(self.lbl_ready)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(_btn("Save details", self.save))
            row.addWidget(_btn("Export e-way bill JSON", self.export))
            row.addStretch()
            row.addWidget(_btn("Clear e-way record", self.clear, "danger"))
            self.outer.addLayout(row)

        def refresh(self):
            only_new = self.filter_box.isChecked()
            rows = []
            for rec in self.service.search_invoices(self.text.text()):
                if only_new and rec["has_ewb"]:
                    continue
                rows.append(rec)
            self.table.setRowCount(len(rows))
            for r, rec in enumerate(rows):
                ew = self.service.get_eway(rec["id"]) or {}
                _put(self.table, r, 0, rec["invoice_no"], user=rec["id"])
                _put(self.table, r, 1, iso_to_display(rec["invoice_date"]))
                _put(self.table, r, 2, rec["customer"])
                _put(self.table, r, 3, fmt_money(rec["grand_total"]), True)
                _put(self.table, r, 4, "Yes" if self.service.eway_needed(rec["id"]) else "No", center=True)
                _put(self.table, r, 5, ew.get("ewb_no") or "-", center=True)
            self._on_select()

        def _on_select(self):
            i = self._first_id()
            ew = (self.service.get_eway(i) or {}) if i is not None else {}
            _set_combo_code(self.mode, ew.get("trans_mode") or "1")
            self.distance.setText(str(ew.get("distance") or "") if ew.get("distance") else "")
            self.vehicle.setText(ew.get("vehicle_no", ""))
            _set_combo_code(self.vtype, ew.get("vehicle_type") or "R")
            self.tname.setText(ew.get("transporter_name", ""))
            self.tid.setText(ew.get("transporter_id", ""))
            self.tdoc.setText(ew.get("trans_doc_no", ""))
            self.tdate.setText(ew.get("trans_doc_date", ""))
            self.ewb.setText(ew.get("ewb_no", ""))
            self.ewb_date.setText(ew.get("ewb_date", ""))
            self.valid.setText(ew.get("valid_upto", ""))
            if i is None:
                self.lbl_ready.setText("")
                return
            errs = self.service.eway_readiness(i)
            self.lbl_ready.setText("<span style='color:#1B7F3B;'>Ready for e-way bill upload.</span>" if not errs else
                                   "<span style='color:#C62828;'><b>Still needed:</b><br>%s</span>" %
                                   "<br>".join("• " + html.escape(e) for e in errs))

        def save(self):
            i = self._first_id()
            if i is None:
                _info(self, "E-Way Bill", "Select an invoice first.")
                return
            rec = {"trans_mode": self.mode.currentData(), "distance": self.distance.text(),
                   "vehicle_no": self.vehicle.text(), "vehicle_type": self.vtype.currentData(),
                   "transporter_name": self.tname.text().strip(), "transporter_id": self.tid.text(),
                   "trans_doc_no": self.tdoc.text().strip(), "trans_doc_date": self.tdate.text().strip(),
                   "ewb_no": self.ewb.text(), "ewb_date": self.ewb_date.text().strip(),
                   "valid_upto": self.valid.text().strip()}
            try:
                self.service.save_eway_details(i, rec)
            except ValidationError as exc:
                _warn(self, "E-Way Bill", _validation_text(exc))
                return
            self.refresh()
            self.win.invoice_changed_elsewhere(i)
            self.win.statusBar().showMessage("E-way bill details saved.", 5000)

        def export(self):
            ids = self.selected_ids()
            if not ids:
                _info(self, "E-Way Bill", "Select one or more invoices first (Ctrl+click for several).")
                return
            try:
                path = self.service.export_eway_json(ids)
            except ValidationError as exc:
                _warn(self, "Cannot export yet", _validation_text(exc, 20))
                return
            self._exported(path, "E-way bill JSON for %d invoice(s)" % len(ids))

        def clear(self):
            i = self._first_id()
            if i is not None:
                self.service.clear_eway(i)
                self.refresh()
                self.win.invoice_changed_elsewhere(i)

    class BackupPanel(QtWidgets.QWidget):
        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            lay = QtWidgets.QVBoxLayout(self)
            lay.addWidget(QtWidgets.QLabel(
                "<b>Backup & Restore</b><br>A backup is one .db file with ALL your invoices, customers, items, "
                "payments and settings. Keep copies on a pen drive or cloud drive too."))
            row = QtWidgets.QHBoxLayout()
            row.addWidget(_btn("Backup to Default Folder", self.default_backup))
            row.addWidget(_btn("Backup to Chosen Location...", self.win.backup_data, "secondary"))
            row.addWidget(_btn("Restore from Backup...", self.win.restore_data, "danger"))
            row.addStretch()
            lay.addLayout(row)
            self.lbl = QtWidgets.QLabel()
            self.lbl.setStyleSheet("color:#555;")
            lay.addWidget(self.lbl)
            self.table = _make_table(["Backup file", "Created", "Size"], stretch=0)
            lay.addWidget(self.table, 1)
            lay.addWidget(_btn("Open backup folder", lambda: self.win._open_url(
                QtCore.QUrl.fromLocalFile(self.service.paths.backup_dir)), "secondary"), 0, Qt.AlignLeft)

        def default_backup(self):
            try:
                path = self.service.create_backup(None)
            except BackupError as exc:
                QtWidgets.QMessageBox.critical(self, "Backup failed", str(exc))
                return
            _info(self, "Backup complete", "Backup saved to:\n%s" % path)
            self.refresh()

        def refresh(self):
            self.lbl.setText("Default backup folder: %s" % self.service.paths.backup_dir)
            files = self.service.list_backup_files()
            self.table.setRowCount(len(files))
            for r, (name, mtime, size) in enumerate(files):
                _put(self.table, r, 0, name)
                _put(self.table, r, 1, datetime.fromtimestamp(mtime).strftime("%d-%m-%Y %H:%M"))
                _put(self.table, r, 2, "%.1f KB" % (size / 1024.0), True)

    class SettingsPanel(QtWidgets.QWidget):
        def __init__(self, win):
            super().__init__()
            self.win, self.service = win, win.service
            outer = QtWidgets.QVBoxLayout(self)
            self.welcome = QtWidgets.QLabel("<b>Welcome!</b> Enter your business details and click <b>Save "
                                            "Settings</b>. They appear at the top of every invoice. You can change "
                                            "them later.")
            self.welcome.setWordWrap(True)
            self.welcome.setVisible(False)
            outer.addWidget(self.welcome)
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(inner)
            scroll.setWidget(inner)
            outer.addWidget(scroll, 1)
            self._logo_b64 = ""

            box = QtWidgets.QGroupBox("Seller (invoice header)")
            f = QtWidgets.QFormLayout(box)
            self.name = QtWidgets.QLineEdit()
            self.address = QtWidgets.QPlainTextEdit()
            self.address.setFixedHeight(64)
            self.city = QtWidgets.QLineEdit()
            self.pin = QtWidgets.QLineEdit()
            self.pin.setMaxLength(6)
            self.pin.setValidator(_regex_validator(r"^\d{0,6}$", self.pin))
            self.state = _state_combo()
            self.gst = QtWidgets.QLineEdit()
            self.gst.setMaxLength(15)
            self.phone = QtWidgets.QLineEdit()
            self.email = QtWidgets.QLineEdit()
            f.addRow("Trade Name *", self.name)
            f.addRow("Address", self.address)
            f.addRow("City / location", self.city)
            f.addRow("PIN code", self.pin)
            f.addRow("State", self.state)
            f.addRow("GST Number", self.gst)
            f.addRow("Contact (phone)", self.phone)
            f.addRow("Email", self.email)
            lrow = QtWidgets.QHBoxLayout()
            self.logo_lbl = QtWidgets.QLabel()
            self.logo_lbl.setFixedSize(90, 60)
            self.logo_lbl.setStyleSheet("border:1px dashed #B7C6E4;")
            self.logo_lbl.setAlignment(Qt.AlignCenter)
            lrow.addWidget(self.logo_lbl)
            lrow.addWidget(_btn("Choose Logo...", self._pick_logo, "secondary"))
            lrow.addWidget(_btn("Remove", self._clear_logo, "secondary"))
            lrow.addStretch()
            f.addRow("Logo (optional)", lrow)
            lay.addWidget(box)
            self.gst.textChanged.connect(self._gst_to_state)

            box2 = QtWidgets.QGroupBox("Invoice defaults and footer")
            f2 = QtWidgets.QFormLayout(box2)
            self.prefix = QtWidgets.QLineEdit()
            self.prefix.setMaxLength(3)
            self.default_gst = QtWidgets.QLineEdit()
            self.hsn = QtWidgets.QLineEdit()
            self.sac = QtWidgets.QLineEdit()
            self.unit = QtWidgets.QLineEdit()
            self.code_prefix = QtWidgets.QLineEdit()
            self.code_prefix.setMaxLength(6)
            self.round_off = QtWidgets.QCheckBox("Round off grand total to nearest rupee")
            self.bank = QtWidgets.QPlainTextEdit()
            self.bank.setFixedHeight(80)
            self.decl = QtWidgets.QPlainTextEdit()
            self.decl.setFixedHeight(56)
            self.terms = QtWidgets.QPlainTextEdit()
            self.terms.setFixedHeight(56)
            f2.addRow("Invoice prefix (max 3)", self.prefix)
            f2.addRow("Default GST % for new rows", self.default_gst)
            f2.addRow("Default HSN code", self.hsn)
            f2.addRow("Shipping SAC code", self.sac)
            f2.addRow("Unit (e.g. NOS, PCS, GMS)", self.unit)
            f2.addRow("Item code prefix", self.code_prefix)
            f2.addRow("", self.round_off)
            f2.addRow("Bank details", self.bank)
            f2.addRow("Declaration", self.decl)
            f2.addRow("Terms & conditions", self.terms)
            lay.addWidget(box2)

            box3 = QtWidgets.QGroupBox("E-way bill")
            f3 = QtWidgets.QFormLayout(box3)
            self.ewb_limit = QtWidgets.QLineEdit()
            f3.addRow("Flag invoices at or above (Rs.)", self.ewb_limit)
            lay.addWidget(box3)

            box4 = QtWidgets.QGroupBox("E-mail & WhatsApp")
            f4 = QtWidgets.QFormLayout(box4)
            self.smtp_host = QtWidgets.QLineEdit()
            self.smtp_host.setPlaceholderText("e.g. smtp.gmail.com")
            self.smtp_port = QtWidgets.QLineEdit()
            self.smtp_port.setValidator(_regex_validator(r"^\d{0,5}$", self.smtp_port))
            self.smtp_sec = QtWidgets.QComboBox()
            self.smtp_sec.addItems(["STARTTLS", "SSL", "None"])
            self.smtp_user = QtWidgets.QLineEdit()
            self.smtp_user.setPlaceholderText("your e-mail address")
            self.smtp_name = QtWidgets.QLineEdit()
            self.smtp_pwd = QtWidgets.QLineEdit()
            self.smtp_pwd.setEchoMode(QtWidgets.QLineEdit.Password)
            self.smtp_remember = QtWidgets.QCheckBox("Remember the password on this computer "
                                                     "(stored un-encrypted in the database and its backups)")
            self.subject = QtWidgets.QLineEdit()
            self.body = QtWidgets.QPlainTextEdit()
            self.body.setFixedHeight(100)
            self.wa = QtWidgets.QPlainTextEdit()
            self.wa.setFixedHeight(70)
            self.cc = QtWidgets.QLineEdit()
            self.cc.setMaximumWidth(60)
            f4.addRow("Mail server (SMTP)", self.smtp_host)
            f4.addRow("Port", self.smtp_port)
            f4.addRow("Security", self.smtp_sec)
            f4.addRow("User name", self.smtp_user)
            f4.addRow("Sender name", self.smtp_name)
            f4.addRow("Password / app password", self.smtp_pwd)
            f4.addRow("", self.smtp_remember)
            f4.addRow("E-mail subject", self.subject)
            f4.addRow("E-mail message", self.body)
            f4.addRow("WhatsApp message", self.wa)
            f4.addRow("Country code", self.cc)
            f4.addRow("", QtWidgets.QLabel("Use {customer} {invoice_no} {date} {amount} {balance} {seller} {phone} "
                                           "in the messages. Gmail / Outlook need an 'app password'."))
            lay.addWidget(box4)
            lay.addStretch()
            outer.addWidget(_btn("Save Settings", self.save), 0, Qt.AlignRight)
            self.refresh()

        def _gst_to_state(self, t):
            code = state_from_gstin(t.strip().upper())
            if code and not _combo_code(self.state):
                _set_combo_code(self.state, code)

        def refresh(self):
            s = self.service.get_settings()
            self._logo_b64 = s["logo_b64"]
            self.name.setText(s["trade_name"])
            self.address.setPlainText(s["address"])
            self.city.setText(s["seller_city"])
            self.pin.setText(s["seller_pincode"])
            _set_combo_code(self.state, s["seller_state_code"])
            self.gst.setText(s["gst_no"])
            self.phone.setText(s["phone"])
            self.email.setText(s["email"])
            self.prefix.setText(s["invoice_prefix"])
            self.default_gst.setText(s["default_gst"])
            self.hsn.setText(s["default_hsn"])
            self.sac.setText(s["shipping_sac"])
            self.unit.setText(s["unit"])
            self.code_prefix.setText(s["item_code_prefix"])
            self.round_off.setChecked(s["round_off"] == "1")
            self.bank.setPlainText(s["bank_details"])
            self.decl.setPlainText(s["declaration"])
            self.terms.setPlainText(s["terms"])
            self.ewb_limit.setText(s["ewb_threshold"])
            self.smtp_host.setText(s["smtp_host"])
            self.smtp_port.setText(s["smtp_port"])
            self.smtp_sec.setCurrentText(s["smtp_security"])
            self.smtp_user.setText(s["smtp_user"])
            self.smtp_name.setText(s["smtp_from_name"])
            self.smtp_pwd.setText(s["smtp_password"])
            self.smtp_remember.setChecked(s["smtp_remember"] == "1")
            self.subject.setText(s["email_subject"])
            self.body.setPlainText(s["email_body"])
            self.wa.setPlainText(s["wa_message"])
            self.cc.setText(s["country_code"])
            self._show_logo()

        def _show_logo(self):
            if self._logo_b64:
                img = QtGui.QImage.fromData(base64.b64decode(self._logo_b64))
                if not img.isNull():
                    self.logo_lbl.setPixmap(QtGui.QPixmap.fromImage(img).scaled(
                        88, 58, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    return
            self.logo_lbl.setPixmap(QtGui.QPixmap())
            self.logo_lbl.setText("No logo")

        def _pick_logo(self):
            fn, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose Logo", "",
                                                          "Images (*.png *.jpg *.jpeg *.bmp)")
            if not fn:
                return
            img = QtGui.QImage(fn)
            if img.isNull():
                _warn(self, "Logo", "That image could not be read.")
                return
            if img.width() > 400 or img.height() > 400:
                img = img.scaled(400, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            ba = QtCore.QByteArray()
            buf = QtCore.QBuffer(ba)
            buf.open(QtCore.QIODevice.WriteOnly)
            img.save(buf, "PNG")
            self._logo_b64 = base64.b64encode(ba.data()).decode("ascii")
            self._show_logo()

        def _clear_logo(self):
            self._logo_b64 = ""
            self._show_logo()

        def save(self):
            data = {"trade_name": self.name.text(), "address": self.address.toPlainText().strip(),
                    "seller_city": self.city.text().strip(), "seller_pincode": self.pin.text().strip(),
                    "seller_state_code": _combo_code(self.state), "gst_no": self.gst.text(),
                    "phone": self.phone.text().strip(), "email": self.email.text().strip(),
                    "invoice_prefix": self.prefix.text().strip(),
                    "default_gst": self.default_gst.text().strip() or "0",
                    "default_hsn": self.hsn.text().strip(), "shipping_sac": self.sac.text().strip(),
                    "unit": self.unit.text().strip() or "NOS", "item_code_prefix": self.code_prefix.text().strip(),
                    "round_off": "1" if self.round_off.isChecked() else "0",
                    "bank_details": self.bank.toPlainText().strip(), "declaration": self.decl.toPlainText().strip(),
                    "terms": self.terms.toPlainText().strip(), "logo_b64": self._logo_b64,
                    "ewb_threshold": self.ewb_limit.text().strip() or "50000",
                    "smtp_host": self.smtp_host.text().strip(), "smtp_port": self.smtp_port.text().strip() or "587",
                    "smtp_security": self.smtp_sec.currentText(), "smtp_user": self.smtp_user.text().strip(),
                    "smtp_from_name": self.smtp_name.text().strip(), "smtp_password": self.smtp_pwd.text(),
                    "smtp_remember": "1" if self.smtp_remember.isChecked() else "0",
                    "email_subject": self.subject.text(), "email_body": self.body.toPlainText(),
                    "wa_message": self.wa.toPlainText(), "country_code": self.cc.text().strip() or "91"}
            try:
                self.service.save_settings(data)
            except ValidationError as exc:
                _warn(self, "Please check", _validation_text(exc))
                return False
            self.welcome.setVisible(False)
            self.refresh()
            self.win.refresh_reference_data()
            self.win._touch()
            self.win.statusBar().showMessage("Settings saved.", 5000)
            return True

    # ------------------------------------------------------------------ main window
    # ------------------------------------------------------------------ login / admin
    class LoginDialog(QtWidgets.QDialog):
        def __init__(self, auth, parent=None):
            super().__init__(parent)
            self.auth, self.user = auth, None
            self.setWindowTitle("%s - Login" % APP_NAME)
            self.setModal(True)
            lay = QtWidgets.QVBoxLayout(self)
            title = QtWidgets.QLabel("<h2>%s</h2>Please sign in to continue." % html.escape(APP_NAME))
            lay.addWidget(title)
            form = QtWidgets.QFormLayout()
            self.ed_user = QtWidgets.QLineEdit()
            self.ed_user.setPlaceholderText("Login ID")
            self.ed_pw = QtWidgets.QLineEdit()
            self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Password)
            self.ed_pw.setPlaceholderText("Password")
            form.addRow("Login ID", self.ed_user)
            form.addRow("Password", self.ed_pw)
            lay.addLayout(form)
            self.chk_show = QtWidgets.QCheckBox("Show password")
            self.chk_show.toggled.connect(lambda on: self.ed_pw.setEchoMode(
                QtWidgets.QLineEdit.Normal if on else QtWidgets.QLineEdit.Password))
            lay.addWidget(self.chk_show)
            self.lbl_msg = QtWidgets.QLabel("")
            self.lbl_msg.setWordWrap(True)
            self.lbl_msg.setStyleSheet("color:#b00020;")
            lay.addWidget(self.lbl_msg)
            row = QtWidgets.QHBoxLayout()
            row.addStretch(1)
            row.addWidget(_btn("Exit", self.reject, "secondary"))
            self.btn_login = _btn("Login", self.try_login)
            self.btn_login.setDefault(True)
            row.addWidget(self.btn_login)
            lay.addLayout(row)
            self.ed_pw.returnPressed.connect(self.try_login)
            self.ed_user.returnPressed.connect(lambda: self.ed_pw.setFocus())
            self.setMinimumWidth(380)

        def try_login(self):
            user, msg = self.auth.authenticate(self.ed_user.text(), self.ed_pw.text())
            if user is None:
                self.lbl_msg.setText(msg)
                self.ed_pw.clear()
                self.ed_pw.setFocus()
                return
            self.user = user
            self.accept()

    class PasswordPairDialog(QtWidgets.QDialog):
        """Create the first administrator, or change one's own password."""

        def __init__(self, title, intro, ask_username=False, ask_old=False, parent=None):
            super().__init__(parent)
            self.setWindowTitle(title)
            self.setModal(True)
            lay = QtWidgets.QVBoxLayout(self)
            lab = QtWidgets.QLabel(intro)
            lab.setWordWrap(True)
            lay.addWidget(lab)
            form = QtWidgets.QFormLayout()
            self.ed_user = QtWidgets.QLineEdit("admin") if ask_username else None
            self.ed_name = QtWidgets.QLineEdit() if ask_username else None
            self.ed_old = QtWidgets.QLineEdit() if ask_old else None
            self.ed_new = QtWidgets.QLineEdit()
            self.ed_new2 = QtWidgets.QLineEdit()
            for w in (self.ed_old, self.ed_new, self.ed_new2):
                if w:
                    w.setEchoMode(QtWidgets.QLineEdit.Password)
            if self.ed_user:
                form.addRow("Admin login ID", self.ed_user)
                form.addRow("Your name", self.ed_name)
            if self.ed_old:
                form.addRow("Current password", self.ed_old)
            form.addRow("New password" if not ask_username else "Password", self.ed_new)
            form.addRow("Confirm password", self.ed_new2)
            lay.addLayout(form)
            self.lbl_msg = QtWidgets.QLabel("")
            self.lbl_msg.setStyleSheet("color:#b00020;")
            self.lbl_msg.setWordWrap(True)
            lay.addWidget(self.lbl_msg)
            row = QtWidgets.QHBoxLayout()
            row.addStretch(1)
            row.addWidget(_btn("Cancel", self.reject, "secondary"))
            row.addWidget(_btn("OK", self._ok))
            lay.addLayout(row)
            self.setMinimumWidth(400)

        def _ok(self):
            if self.ed_new.text() != self.ed_new2.text():
                self.lbl_msg.setText("The two passwords do not match.")
                return
            if len(self.ed_new.text()) < 6:
                self.lbl_msg.setText("Password must be at least 6 characters.")
                return
            self.accept()

    def first_run_admin_setup(auth, parent=None):
        """Create the first administrator. Returns the new admin's user dict, or None if cancelled."""
        dlg = PasswordPairDialog(
            "Create administrator", "<b>First-time setup.</b> Create the administrator account. The administrator "
            "manages customer logins and their start / end dates.<br><b>Keep this password safe - it cannot be "
            "recovered.</b>", ask_username=True, parent=parent)
        while dlg.exec():
            try:
                uid = auth.create_user(dlg.ed_user.text(), dlg.ed_new.text(), "admin", dlg.ed_name.text())
                return auth.get_user(uid)
            except AuthError as exc:
                dlg.lbl_msg.setText(str(exc))
        return None

    def change_password_dialog(auth, user, parent=None):
        dlg = PasswordPairDialog("Change password", "Choose a new password (at least 6 characters).", ask_old=True,
                                 parent=parent)
        while dlg.exec():
            try:
                auth.change_own_password(user["id"], dlg.ed_old.text(), dlg.ed_new.text())
                _info(parent, "Password changed", "Your password has been changed.")
                return True
            except AuthError as exc:
                dlg.lbl_msg.setText(str(exc))
        return False

    class AdminPanel(QtWidgets.QWidget):
        """Administrator only: create customer logins with a start and end date."""

        def __init__(self, win):
            super().__init__()
            self.win, self.auth = win, win.auth
            self.uid = None
            lay = QtWidgets.QHBoxLayout(self)
            left = QtWidgets.QVBoxLayout()
            left.addWidget(QtWidgets.QLabel("<b>Users</b>"))
            self.table = _make_table(["Login ID", "Name", "Role", "Valid from", "Valid to", "Days left", "Status",
                                      "Last login"], stretch=1)
            left.addWidget(self.table, 3)
            left.addWidget(QtWidgets.QLabel("<b>Recent login activity</b>"))
            self.hist = _make_table(["When", "Login ID", "Result", "Note"], stretch=3)
            left.addWidget(self.hist, 2)
            lay.addLayout(left, 3)
            box = QtWidgets.QGroupBox("User details")
            g = QtWidgets.QGridLayout(box)
            self.ed_login = QtWidgets.QLineEdit()
            self.ed_name = QtWidgets.QLineEdit()
            self.cb_role = QtWidgets.QComboBox()
            self.cb_role.addItem("User (customer)", "user")
            self.cb_role.addItem("Administrator", "admin")
            self.d_start = _date_edit()
            self.d_end = _date_edit(QtCore.QDate.currentDate().addYears(1))
            self.chk_active = QtWidgets.QCheckBox("Account enabled")
            self.chk_active.setChecked(True)
            self.ed_pw = QtWidgets.QLineEdit()
            self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Password)
            self.ed_pw2 = QtWidgets.QLineEdit()
            self.ed_pw2.setEchoMode(QtWidgets.QLineEdit.Password)
            rows = (("Login ID *", self.ed_login), ("Full name", self.ed_name), ("Role", self.cb_role),
                    ("Start date *", self.d_start), ("End date *", self.d_end), ("", self.chk_active),
                    ("Password", self.ed_pw), ("Confirm password", self.ed_pw2))
            for i, (lab, w) in enumerate(rows):
                g.addWidget(QtWidgets.QLabel(lab), i, 0)
                g.addWidget(w, i, 1)
            n = len(rows)
            ext = QtWidgets.QHBoxLayout()
            ext.addWidget(QtWidgets.QLabel("Extend end date:"))
            for days, text in ((30, "+30 days"), (90, "+90 days"), (365, "+1 year")):
                ext.addWidget(_btn(text, lambda _c=False, d=days: self.extend(d), "secondary"))
            g.addLayout(ext, n, 0, 1, 2)
            self.lbl_note = QtWidgets.QLabel("Administrators are not limited by dates. Leave the password blank when "
                                             "updating to keep the current one; type one to reset it.")
            self.lbl_note.setWordWrap(True)
            g.addWidget(self.lbl_note, n + 1, 0, 1, 2)
            br = QtWidgets.QHBoxLayout()
            br.addWidget(_btn("Add User", self.add))
            br.addWidget(_btn("Update Selected", self.update_selected, "secondary"))
            br.addWidget(_btn("Clear", self.clear, "secondary"))
            br.addWidget(_btn("Delete", self.delete, "danger"))
            g.addLayout(br, n + 2, 0, 1, 2)
            g.setRowStretch(n + 3, 1)
            lay.addWidget(box, 2)
            self.table.itemSelectionChanged.connect(self._selected)
            self.cb_role.currentIndexChanged.connect(self._role_changed)

        def _role_changed(self, _i):
            is_admin = self.cb_role.currentData() == "admin"
            self.d_start.setEnabled(not is_admin)
            self.d_end.setEnabled(not is_admin)

        def refresh(self):
            users = self.auth.list_users()
            self.table.blockSignals(True)
            self.table.setRowCount(len(users))
            for r, u in enumerate(users):
                st = self.auth.validity_status(u)
                left = self.auth.days_left(u)
                _put(self.table, r, 0, u["username"], user=u["id"])
                _put(self.table, r, 1, u["full_name"])
                _put(self.table, r, 2, "Administrator" if u["role"] == "admin" else "User")
                _put(self.table, r, 3, iso_to_display(u["start_date"]) if u["start_date"] else "-", center=True)
                _put(self.table, r, 4, iso_to_display(u["end_date"]) if u["end_date"] else "-", center=True)
                _put(self.table, r, 5, "-" if left is None else str(left), center=True)
                _put(self.table, r, 6, st.title(), center=True)
                _put(self.table, r, 7, (u["last_login"] or "").replace("T", " "))
                if st in ("expired", "disabled"):
                    for c in range(8):
                        self.table.item(r, c).setForeground(QtGui.QBrush(QtGui.QColor("#b00020")))
            self.table.clearSelection()
            self.table.setCurrentCell(-1, -1)
            self.table.blockSignals(False)
            hist = self.auth.login_history(100)
            self.hist.setRowCount(len(hist))
            for r, h in enumerate(hist):
                _put(self.hist, r, 0, h["at"].replace("T", " "))
                _put(self.hist, r, 1, h["username"])
                _put(self.hist, r, 2, "Success" if h["ok"] else "Failed")
                _put(self.hist, r, 3, h["note"])

        def _selected(self):
            r = self.table.currentRow()
            if r < 0:
                return
            u = self.auth.get_user(self.table.item(r, 0).data(Qt.UserRole))
            if not u:
                return
            self.uid = u["id"]
            self.ed_login.setText(u["username"])
            self.ed_login.setReadOnly(True)
            self.ed_name.setText(u["full_name"])
            self.cb_role.setCurrentIndex(self.cb_role.findData(u["role"]))
            if u["start_date"]:
                self.d_start.setDate(QtCore.QDate.fromString(u["start_date"], "yyyy-MM-dd"))
            if u["end_date"]:
                self.d_end.setDate(QtCore.QDate.fromString(u["end_date"], "yyyy-MM-dd"))
            self.chk_active.setChecked(bool(u["active"]))
            self.ed_pw.clear()
            self.ed_pw2.clear()

        def clear(self):
            self.uid = None
            self.table.clearSelection()
            self.ed_login.setReadOnly(False)
            for w in (self.ed_login, self.ed_name, self.ed_pw, self.ed_pw2):
                w.clear()
            self.cb_role.setCurrentIndex(0)
            self.d_start.setDate(QtCore.QDate.currentDate())
            self.d_end.setDate(QtCore.QDate.currentDate().addYears(1))
            self.chk_active.setChecked(True)
            self.ed_login.setFocus()

        def _dates(self):
            return self.d_start.date().toString("yyyy-MM-dd"), self.d_end.date().toString("yyyy-MM-dd")

        def _pw_ok(self, required):
            if self.ed_pw.text() != self.ed_pw2.text():
                _warn(self, "Please check", "The two passwords do not match.")
                return False
            if required and not self.ed_pw.text():
                _warn(self, "Please check", "Enter a password for the new user.")
                return False
            return True

        def add(self):
            if not self._pw_ok(True):
                return
            s, e = self._dates()
            try:
                self.auth.create_user(self.ed_login.text(), self.ed_pw.text(), self.cb_role.currentData(),
                                      self.ed_name.text(), s, e)
            except AuthError as exc:
                _warn(self, "Please check", str(exc))
                return
            self.clear()
            self.refresh()
            self.win.statusBar().showMessage("User added.", 4000)

        def update_selected(self):
            if self.uid is None:
                _info(self, "Admin", "Select a user in the list first (or use Add User).")
                return
            if not self._pw_ok(False):
                return
            s, e = self._dates()
            try:
                self.auth.update_user(self.uid, self.ed_name.text(), self.cb_role.currentData(), s, e,
                                      self.chk_active.isChecked())
                if self.ed_pw.text():
                    self.auth.set_password(self.uid, self.ed_pw.text())
            except AuthError as exc:
                _warn(self, "Please check", str(exc))
                return
            self.ed_pw.clear()
            self.ed_pw2.clear()
            self.refresh()
            self.win.statusBar().showMessage("User updated.", 4000)

        def extend(self, days):
            base = max(self.d_end.date(), QtCore.QDate.currentDate())
            self.d_end.setDate(base.addDays(days))
            if self.uid is not None:
                self.update_selected()

        def delete(self):
            if self.uid is None:
                _info(self, "Admin", "Select a user first.")
                return
            if self.uid == self.win.user["id"]:
                _warn(self, "Admin", "You cannot delete the account you are logged in with.")
                return
            if QtWidgets.QMessageBox.question(
                    self, "Delete user", "Delete login '%s'? This cannot be undone." % self.ed_login.text(),
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                return
            try:
                self.auth.delete_user(self.uid)
            except AuthError as exc:
                _warn(self, "Admin", str(exc))
                return
            self.clear()
            self.refresh()

    class MainWindow(QtWidgets.QMainWindow):
        TAB_NAMES = ("Invoice", "Invoices", "Customers", "Payments", "Items", "Reports", "E-Invoice", "E-Way Bill",
                     "Backup & Restore", "Settings")

        def __init__(self, service, auth=None, user=None):
            super().__init__()
            self.service = service
            self.auth, self.user = auth, user
            self.restart_login = False
            self._force_close = False
            self.TAB_NAMES = type(self).TAB_NAMES + (("Admin",) if auth and user and user["role"] == "admin" else ())
            self.current_id = None
            self._dirty = False
            self._loading = False
            self.setWindowTitle(APP_NAME)
            self.resize(1440, 840)
            self._build_ui()
            self._preview_timer = QtCore.QTimer(self)
            self._preview_timer.setSingleShot(True)
            self._preview_timer.setInterval(200)
            self._preview_timer.timeout.connect(self._refresh_preview)
            self.reset_form()

        # ---- construction
        def _btn(self, text, slot, name=None, shortcut=None):
            b = QtWidgets.QPushButton(text)
            if name:
                b.setObjectName(name)
            if shortcut:
                b.setShortcut(shortcut)
                b.setToolTip("%s  (%s)" % (text, shortcut))
            b.clicked.connect(lambda _c=False: slot())
            return b

        def _build_ui(self):
            root = QtWidgets.QWidget()
            root.setObjectName("root")
            self.setCentralWidget(root)
            v = QtWidgets.QVBoxLayout(root)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            banner = QtWidgets.QFrame()
            banner.setObjectName("banner")
            bl = QtWidgets.QHBoxLayout(banner)
            bl.setContentsMargins(16, 8, 16, 8)
            t = QtWidgets.QLabel(APP_NAME)
            t.setObjectName("bannerTitle")
            self.lbl_trade = QtWidgets.QLabel()
            self.lbl_trade.setObjectName("bannerSub")
            self.lbl_trade.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.b_backup = self._btn("Backup Data", self.backup_data, "bannerBtn", "Ctrl+B")
            self.b_restore = self._btn("Restore Data", self.restore_data, "bannerBtn")
            self.b_about = self._btn("About", self.show_about, "bannerBtn")
            bl.addWidget(t)
            bl.addStretch()
            bl.addWidget(self.lbl_trade)
            bl.addSpacing(14)
            for b in (self.b_backup, self.b_restore, self.b_about):
                bl.addWidget(b)
            v.addWidget(banner)

            self.tabs = QtWidgets.QTabWidget()
            self.tabs.setDocumentMode(True)
            v.addWidget(self.tabs, 1)

            # ---- tab 0: the invoice entry screen
            body = QtWidgets.QWidget()
            bv = QtWidgets.QVBoxLayout(body)
            bv.setContentsMargins(12, 10, 12, 6)
            ar = QtWidgets.QHBoxLayout()
            self.b_new = self._btn("New", self.new_invoice, shortcut="Ctrl+N")
            self.b_save = self._btn("Save", self.save_invoice, shortcut="Ctrl+S")
            self.b_print = self._btn("Print", self.print_invoice, shortcut="Ctrl+P")
            self.b_pdf = self._btn("Export PDF", self.export_pdf, shortcut="Ctrl+E")
            self.b_wa = self._btn("WhatsApp", self.send_whatsapp, "secondary")
            self.b_email = self._btn("E-mail", self.send_email, "secondary")
            self.b_dup = self._btn("Duplicate", self.duplicate_current, "secondary")
            self.b_pay = self._btn("Record Payment", self.record_payment, "secondary")
            self.b_search = self._btn("Search", self.search_invoices, shortcut="Ctrl+F")
            self.b_delete = self._btn("Delete", self.delete_invoice, "danger", "Ctrl+D")
            self.b_clear = self._btn("Clear", self.clear_form, "secondary")
            for b in (self.b_new, self.b_save, self.b_print, self.b_pdf, self.b_wa, self.b_email, self.b_dup,
                      self.b_pay, self.b_search, self.b_delete, self.b_clear):
                ar.addWidget(b)
            ar.addStretch()
            bv.addLayout(ar)

            split = QtWidgets.QSplitter(Qt.Horizontal)
            bv.addWidget(split, 1)
            left = QtWidgets.QWidget()
            lv = QtWidgets.QVBoxLayout(left)
            lv.setContentsMargins(0, 0, 6, 0)
            lscroll = QtWidgets.QScrollArea()
            lscroll.setWidgetResizable(True)
            lscroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            lscroll.setWidget(left)
            split.addWidget(lscroll)

            g1 = QtWidgets.QGroupBox("Invoice")
            f1 = QtWidgets.QGridLayout(g1)
            self.ed_no = QtWidgets.QLineEdit()
            self.ed_no.setReadOnly(True)
            self.ed_no.setMinimumWidth(150)
            self.ed_date = _date_edit()
            self.cb_pos = _state_combo()
            self.chk_igst = QtWidgets.QCheckBox("Inter-state sale (IGST)")
            f1.addWidget(QtWidgets.QLabel("Invoice No"), 0, 0)
            f1.addWidget(self.ed_no, 0, 1)
            f1.addWidget(QtWidgets.QLabel("Date"), 0, 2)
            f1.addWidget(self.ed_date, 0, 3)
            f1.addWidget(QtWidgets.QLabel("Place of supply"), 0, 4)
            f1.addWidget(self.cb_pos, 0, 5)
            f1.addWidget(self.chk_igst, 0, 6)
            f1.setColumnStretch(5, 3)
            g2 = QtWidgets.QGroupBox("Customer Details")
            f2 = QtWidgets.QGridLayout(g2)
            self.ed_cname = QtWidgets.QLineEdit()
            self.ed_cname.setPlaceholderText("Customer name * (type to pick a saved customer)")
            self.ed_cmobile = QtWidgets.QLineEdit()
            self.ed_cmobile.setMaxLength(15)
            self.ed_cgst = QtWidgets.QLineEdit()
            self.ed_cgst.setMaxLength(15)
            self.ed_cgst.setPlaceholderText("optional")
            self.ed_caddr = QtWidgets.QPlainTextEdit()
            self.ed_caddr.setFixedHeight(44)
            self.ed_ccity = QtWidgets.QLineEdit()
            self.ed_cpin = QtWidgets.QLineEdit()
            self.ed_cpin.setMaxLength(6)
            self.ed_cpin.setValidator(_regex_validator(r"^\d{0,6}$", self.ed_cpin))
            self.cb_cstate = _state_combo()
            self.ed_cemail = QtWidgets.QLineEdit()
            self.ed_cemail.setPlaceholderText("for e-mailing the invoice")
            f2.addWidget(QtWidgets.QLabel("Name *"), 0, 0)
            f2.addWidget(self.ed_cname, 0, 1, 1, 5)
            f2.addWidget(QtWidgets.QLabel("Mobile"), 1, 0)
            f2.addWidget(self.ed_cmobile, 1, 1)
            f2.addWidget(QtWidgets.QLabel("GSTIN"), 1, 2)
            f2.addWidget(self.ed_cgst, 1, 3)
            f2.addWidget(QtWidgets.QLabel("E-mail"), 1, 4)
            f2.addWidget(self.ed_cemail, 1, 5)
            f2.addWidget(QtWidgets.QLabel("Address"), 2, 0, Qt.AlignTop)
            f2.addWidget(self.ed_caddr, 2, 1, 1, 5)
            f2.addWidget(QtWidgets.QLabel("City"), 3, 0)
            f2.addWidget(self.ed_ccity, 3, 1)
            f2.addWidget(QtWidgets.QLabel("PIN"), 3, 2)
            f2.addWidget(self.ed_cpin, 3, 3)
            f2.addWidget(QtWidgets.QLabel("State"), 3, 4)
            f2.addWidget(self.cb_cstate, 3, 5)
            self._cust_completer = QtWidgets.QCompleter([], self)
            self._cust_completer.setCaseSensitivity(Qt.CaseInsensitive)
            self._cust_completer.setFilterMode(Qt.MatchContains)
            self.ed_cname.setCompleter(self._cust_completer)
            lv.addWidget(g1)
            lv.addWidget(g2)

            gi = QtWidgets.QGroupBox("Items  (pick from the drop-down or type a name / item code)")
            gl = QtWidgets.QVBoxLayout(gi)
            self.table = ItemTable(self.service)
            self.table.setMinimumHeight(110)
            gl.addWidget(self.table, 1)
            rr = QtWidgets.QHBoxLayout()
            self.b_addrow = self._btn("Add Row", lambda: (self.table.add_row(), self._touch()), "secondary")
            self.b_delrow = self._btn("Delete Row", self.delete_row, "secondary")
            self.b_disc = self._btn("Discount % for all rows...", self.discount_all, "secondary")
            rr.addWidget(self.b_addrow)
            rr.addWidget(self.b_delrow)
            rr.addWidget(self.b_disc)
            gl.addLayout(rr)
            rr2 = QtWidgets.QHBoxLayout()
            shipbox = QtWidgets.QGroupBox("Shipping Charges")
            sl = QtWidgets.QHBoxLayout(shipbox)
            self.ed_ship = QtWidgets.QLineEdit()
            self.ed_ship.setPlaceholderText("0.00")
            self.ed_ship.setMaximumWidth(110)
            self.ed_ship.setAlignment(Qt.AlignRight)
            self.ed_ship.setValidator(_regex_validator(r"^\d{0,8}(\.\d{0,2})?$", self.ed_ship))
            self.ed_ship_gst = QtWidgets.QLineEdit("0")
            self.ed_ship_gst.setMaximumWidth(55)
            self.ed_ship_gst.setAlignment(Qt.AlignRight)
            self.ed_ship_gst.setValidator(_regex_validator(r"^\d{0,3}(\.\d{0,2})?$", self.ed_ship_gst))
            shipbox.setMinimumWidth(250)
            shipbox.setMaximumHeight(80)
            sl.addWidget(QtWidgets.QLabel("Amount"))
            sl.addWidget(self.ed_ship)
            sl.addWidget(QtWidgets.QLabel("GST %"))
            sl.addWidget(self.ed_ship_gst)
            rr2.addWidget(shipbox)
            notebox = QtWidgets.QGroupBox("Notes (printed on the invoice)")
            notebox.setMaximumHeight(80)
            nl = QtWidgets.QVBoxLayout(notebox)
            self.ed_notes = QtWidgets.QPlainTextEdit()
            self.ed_notes.setFixedHeight(34)
            nl.addWidget(self.ed_notes)
            rr2.addWidget(notebox, 1)
            tg = QtWidgets.QGridLayout()
            (self.lb_sub, self.lb_disc, self.lb_ship, self.lb_taxable, self.lb_gst, self.lb_round,
             self.lb_grand) = (QtWidgets.QLabel("0.00") for _ in range(7))
            self.lb_grand.setObjectName("grand")
            for i, (txt, w) in enumerate((("Items total", self.lb_sub), ("Discount", self.lb_disc),
                                          ("Shipping", self.lb_ship), ("Taxable value", self.lb_taxable),
                                          ("Total GST", self.lb_gst), ("Round Off", self.lb_round),
                                          ("Grand Total", self.lb_grand))):
                lab = QtWidgets.QLabel(txt)
                lab.setObjectName("totalLabel")
                tg.addWidget(lab, i, 0, Qt.AlignRight)
                w.setAlignment(Qt.AlignRight)
                tg.addWidget(w, i, 1)
            tg.setColumnMinimumWidth(1, 120)
            tg.setVerticalSpacing(1)
            rr2.addLayout(tg)
            gl.addLayout(rr2)
            self.lb_words = QtWidgets.QLabel()
            self.lb_words.setObjectName("words")
            self.lb_words.setWordWrap(True)
            gl.addWidget(self.lb_words)
            self.lb_status = QtWidgets.QLabel()
            gl.addWidget(self.lb_status)
            lv.addWidget(gi, 1)

            gp = QtWidgets.QGroupBox("Invoice Preview")
            pl = QtWidgets.QVBoxLayout(gp)
            self.preview = PreviewPane()
            pl.addWidget(self.preview)
            split.addWidget(gp)
            split.setStretchFactor(0, 6)
            split.setStretchFactor(1, 5)
            split.setSizes([940, 500])
            self.tabs.addTab(body, "Invoice")

            # ---- the other tabs
            self.panels = {}
            for name, cls in (("Invoices", InvoicesPanel), ("Customers", CustomersPanel), ("Payments", PaymentsPanel),
                              ("Items", ItemsPanel), ("Reports", ReportsPanel), ("E-Invoice", EInvoicePanel),
                              ("E-Way Bill", EWayPanel), ("Backup & Restore", BackupPanel),
                              ("Settings", SettingsPanel)):
                p = cls(self)
                self.panels[name] = p
                self.tabs.addTab(p, name.replace("&", "&&"))
            if "Admin" in self.TAB_NAMES:
                p = AdminPanel(self)
                self.panels["Admin"] = p
                self.tabs.addTab(p, "Admin")
            self.tabs.currentChanged.connect(self._tab_changed)

            self.statusBar().showMessage("Data folder: " + self.service.paths.root)
            if self.auth and self.user:
                self._build_session_widgets()

            # live updates
            self.table.dataEdited.connect(self._touch)
            for w in (self.ed_cname, self.ed_cmobile, self.ed_cgst, self.ed_ccity, self.ed_cpin, self.ed_cemail):
                w.textChanged.connect(lambda _t: self._touch())
            self.ed_caddr.textChanged.connect(self._touch)
            self.ed_notes.textChanged.connect(self._touch)
            self.chk_igst.toggled.connect(lambda _b: self._touch())
            self.ed_ship.textChanged.connect(lambda _t: self._touch())
            self.ed_ship_gst.textChanged.connect(lambda _t: self._touch())
            self.ed_date.dateChanged.connect(self._date_changed)
            self.ed_cname.editingFinished.connect(self._autofill_customer)
            self.ed_cgst.textChanged.connect(self._gstin_typed)
            self.cb_cstate.currentIndexChanged.connect(self._customer_state_changed)
            self.cb_pos.currentIndexChanged.connect(self._pos_changed)

        # ---- login session
        def _build_session_widgets(self):
            self.lbl_user = QtWidgets.QLabel()
            self.statusBar().addPermanentWidget(self.lbl_user)
            b1 = QtWidgets.QPushButton("Change password")
            b1.clicked.connect(lambda: change_password_dialog(self.auth, self.user, self))
            b2 = QtWidgets.QPushButton("Log out")
            b2.clicked.connect(self.logout)
            self.statusBar().addPermanentWidget(b1)
            self.statusBar().addPermanentWidget(b2)
            self._update_user_label()
            self._session_timer = QtCore.QTimer(self)
            self._session_timer.setInterval(60_000)
            self._session_timer.timeout.connect(self._check_session)
            self._session_timer.start()

        def _update_user_label(self):
            left = self.auth.days_left(self.user)
            txt = "Logged in: <b>%s</b>" % html.escape(self.user["username"])
            if self.user["role"] == "admin":
                txt += " (Administrator)"
            elif left is not None:
                txt += " &nbsp;|&nbsp; valid until %s (%d day%s left)" % (
                    iso_to_display(self.user["end_date"]), left, "" if left == 1 else "s")
                if left <= 7:
                    txt = "<span style='color:#b00020'>%s</span>" % txt
            self.lbl_user.setText(txt)

        def _check_session(self):
            """Every minute: end the session if the login has expired / been disabled / the clock was set back."""
            fresh = self.auth.get_user(self.user["id"])
            problem = "This login has been removed." if not fresh else self.auth.access_problem(fresh)
            if problem:
                self._session_timer.stop()
                QtWidgets.QMessageBox.warning(self, APP_NAME, problem + "\n\nThe application will now close. "
                                              "Unsaved invoice changes cannot be kept.")
                self._force_close = True
                self.close()
                return
            self.auth.touch_clock()
            self.user = fresh
            self._update_user_label()

        def logout(self):
            if not self.confirm_discard():
                return
            self.restart_login = True
            self._force_close = True
            self.close()

        # ---- tabs
        def show_tab(self, name):
            self.tabs.setCurrentIndex(self.TAB_NAMES.index(name))

        def current_tab_name(self):
            return self.TAB_NAMES[self.tabs.currentIndex()]

        def _tab_changed(self, i):
            p = self.panels.get(self.TAB_NAMES[i])
            if p is not None and hasattr(p, "refresh"):
                p.refresh()

        # ---- state helpers
        def _touch(self):
            if self._loading:
                return
            self._dirty = True
            self._update_totals()
            self._preview_timer.start()
            self._update_title()

        def _update_title(self):
            mode = ("Editing " + self.ed_no.text()) if self.current_id else "New invoice"
            self.setWindowTitle("%s  -  %s%s" % (APP_NAME, mode, "  *" if self._dirty else ""))

        def _date_changed(self, _d):
            if self.current_id is None and not self._loading:
                self.ed_no.setText(self.service.next_invoice_no(self.ed_date.date().toPython()))
            self._touch()

        def _gstin_typed(self, t):
            code = state_from_gstin(t.strip().upper())
            if code and not self._loading and not _combo_code(self.cb_cstate):
                _set_combo_code(self.cb_cstate, code)

        def _customer_state_changed(self, _i):
            if self._loading:
                return
            code = _combo_code(self.cb_cstate)
            if code:                                      # supply normally goes to the buyer's state
                _set_combo_code(self.cb_pos, code)
            self._touch()

        def _pos_changed(self, _i):
            if self._loading:
                return
            pos = _combo_code(self.cb_pos)
            if pos and self.service.seller_state():
                self.chk_igst.setChecked(self.service.is_igst_for(pos))
            self._touch()

        def _autofill_customer(self):
            name = self.ed_cname.text().strip()
            if not name or self.ed_caddr.toPlainText().strip() or self.ed_cmobile.text().strip():
                return
            rec = self.service.customer_lookup(name)
            if rec:
                self._set_customer_fields(rec)
                self._touch()

        def _set_customer_fields(self, rec):
            self._loading = True
            self.ed_caddr.setPlainText(rec.get("address", ""))
            self.ed_cmobile.setText(rec.get("mobile", ""))
            self.ed_cgst.setText(rec.get("gst_no", rec.get("gst", "")))
            self.ed_cemail.setText(rec.get("email", ""))
            self.ed_ccity.setText(rec.get("city", ""))
            self.ed_cpin.setText(rec.get("pincode", ""))
            _set_combo_code(self.cb_cstate, rec.get("state_code", ""))
            if rec.get("state_code"):
                _set_combo_code(self.cb_pos, rec["state_code"])
                if self.service.seller_state():
                    self.chk_igst.setChecked(self.service.is_igst_for(rec["state_code"]))
            self._loading = False

        def collect(self):
            return {"invoice_no": self.ed_no.text(), "invoice_date": self.ed_date.date().toString("yyyy-MM-dd"),
                    "is_igst": self.chk_igst.isChecked(), "place_of_supply": _combo_code(self.cb_pos),
                    "notes": self.ed_notes.toPlainText(),
                    "shipping": self.ed_ship.text(), "shipping_gst": self.ed_ship_gst.text(),
                    "customer": {"name": self.ed_cname.text(), "address": self.ed_caddr.toPlainText(),
                                 "mobile": self.ed_cmobile.text(), "gst": self.ed_cgst.text(),
                                 "email": self.ed_cemail.text(), "city": self.ed_ccity.text(),
                                 "pincode": self.ed_cpin.text(), "state_code": _combo_code(self.cb_cstate)},
                    "lines": self.table.lines()}

        def _update_totals(self):
            d = self.collect()
            res = self.service.calculate(d["lines"], d["is_igst"], shipping=d["shipping"],
                                         shipping_gst=d["shipping_gst"])
            self.lb_sub.setText(fmt_money(res["items_gross"]))
            self.lb_disc.setText(("- " + fmt_money(res["discount_total"])) if res["discount_total"] else "0.00")
            self.lb_ship.setText(fmt_money(res["shipping"]))
            self.lb_taxable.setText(fmt_money(res["subtotal"]))
            self.lb_gst.setText(fmt_money(res["total_gst"]))
            self.lb_round.setText(fmt_money(res["round_off"]))
            self.lb_grand.setText("Rs. " + fmt_money(res["grand_total"]))
            self.lb_words.setText(res["words"] if res["lines"] else "")

        def _update_status_label(self):
            if self.current_id is None:
                self.lb_status.setText("")
                return
            info = self.service.invoice_payment_info(self.current_id)
            if not info:
                self.lb_status.setText("")
                return
            color = {"Paid": "#1B7F3B", "Partly paid": "#B26A00", "Unpaid": "#C62828"}[info["status"]]
            bits = ["Payment: <b style='color:%s;'>%s</b> - received Rs. %s, balance Rs. %s" % (
                color, info["status"], fmt_money(info["paid"]), fmt_money(info["balance"]))]
            e = self.service.get_einvoice(self.current_id)
            if e and e.get("irn"):
                bits.append("E-invoice: IRN recorded")
            w = self.service.get_eway(self.current_id)
            if w and w.get("ewb_no"):
                bits.append("E-way bill: %s" % w["ewb_no"])
            self.lb_status.setText("  |  ".join(bits))

        def _refresh_preview(self):
            self.preview.show_doc(self.service.build_doc(self.collect(), invoice_id=self.current_id))

        def refresh_reference_data(self):
            s = self.service.get_settings()
            self.table.default_gst = s["default_gst"]
            self.table.default_hsn = s["default_hsn"]
            self.lbl_trade.setText(s["trade_name"])
            self.table.reset_rate_cache()
            self._cust_completer.setModel(QtCore.QStringListModel(self.service.customer_names()))

        def _blank_form_fields(self):
            for w in (self.ed_cname, self.ed_cmobile, self.ed_cgst, self.ed_cemail, self.ed_ccity, self.ed_cpin):
                w.clear()
            self.ed_caddr.clear()
            self.ed_notes.clear()
            _set_combo_code(self.cb_cstate, "")
            _set_combo_code(self.cb_pos, "")
            self.chk_igst.setChecked(False)
            self.ed_ship.clear()

        def reset_form(self, keep_no=False):
            self._loading = True
            self.current_id = None
            self.refresh_reference_data()
            self.ed_date.setDate(QtCore.QDate.currentDate())
            self.ed_no.setText(self.service.next_invoice_no())
            self._blank_form_fields()
            self.ed_ship_gst.setText(self.service.get_settings()["default_gst"])
            self.table.clear_all()
            self._loading = False
            self._dirty = False
            self._update_totals()
            self._refresh_preview()
            self._update_title()
            self._update_status_label()
            self.ed_cname.setFocus()

        def load_into_form(self, data):
            self._loading = True
            self.refresh_reference_data()
            self.current_id = data.get("id")
            self.ed_no.setText(data["invoice_no"] or self.service.next_invoice_no())
            self.ed_date.setDate(QtCore.QDate.fromString(data["invoice_date"], "yyyy-MM-dd"))
            c = data["customer"]
            self.ed_cname.setText(c["name"])
            self.ed_cmobile.setText(c["mobile"])
            self.ed_cgst.setText(c["gst"])
            self.ed_caddr.setPlainText(c["address"])
            self.ed_cemail.setText(c.get("email", ""))
            self.ed_ccity.setText(c.get("city", ""))
            self.ed_cpin.setText(c.get("pincode", ""))
            _set_combo_code(self.cb_cstate, c.get("state_code", ""))
            _set_combo_code(self.cb_pos, data.get("place_of_supply", ""))
            self.chk_igst.setChecked(data["is_igst"])
            self.ed_notes.setPlainText(data.get("notes", ""))
            self.ed_ship.setText(data.get("shipping", ""))
            self.ed_ship_gst.setText(data.get("shipping_gst", "0"))
            self.table.set_lines(data["lines"])
            self._loading = False
            self._dirty = False
            self._update_totals()
            self._refresh_preview()
            self._update_title()
            self._update_status_label()

        def _has_content(self):
            return bool(self.ed_cname.text().strip() or self.ed_ship.text().strip() or any(
                not self.table.row_is_blank(r) for r in range(self.table.rowCount())))

        def confirm_discard(self):
            """True if it is OK to leave the current invoice."""
            if not (self._dirty and self._has_content()):
                return True
            ans = QtWidgets.QMessageBox.question(
                self, "Unsaved changes", "This invoice has unsaved changes. Save it first?",
                QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Discard | QtWidgets.QMessageBox.Cancel,
                QtWidgets.QMessageBox.Save)
            if ans == QtWidgets.QMessageBox.Save:
                return self.save_invoice()
            return ans == QtWidgets.QMessageBox.Discard

        def _show_validation(self, exc):
            QtWidgets.QMessageBox.warning(self, "Please correct the following", _validation_text(exc))

        def _open_url(self, target):
            """Open a web / mailto link or a local folder. (One place, so tests can intercept it.)"""
            url = QtCore.QUrl(target) if isinstance(target, str) else target
            return QtGui.QDesktopServices.openUrl(url)

        # ---- actions
        def new_invoice(self):
            if self.confirm_discard():
                self.reset_form()
                self.show_tab("Invoice")

        def new_invoice_for(self, rec):
            """Start a new invoice for a saved customer (from the Customers tab)."""
            if not self.confirm_discard():
                return
            self.reset_form()
            self._loading = True
            self.ed_cname.setText(rec["name"])
            self._loading = False
            self._set_customer_fields(rec)
            self._dirty = False
            self._touch()
            self.show_tab("Invoice")

        def open_invoice(self, invoice_id):
            if not self.confirm_discard():
                return
            data = self.service.load_invoice(invoice_id)
            if data:
                self.load_into_form(data)
                self.show_tab("Invoice")
            else:
                QtWidgets.QMessageBox.warning(self, "Open", "That invoice could not be found.")

        def duplicate_invoice(self, invoice_id):
            if not self.confirm_discard():
                return
            data = self.service.duplicate_data(invoice_id)
            if not data:
                return
            self.load_into_form(data)
            self.current_id = None
            self._loading = True
            self.ed_no.setText(self.service.next_invoice_no(self.ed_date.date().toPython()))
            self._loading = False
            self._dirty = True
            self._update_title()
            self._update_status_label()
            self.show_tab("Invoice")
            self.statusBar().showMessage("Copy created - change what you need, then Save.", 8000)

        def duplicate_current(self):
            if self.current_id is None:
                QtWidgets.QMessageBox.information(self, "Duplicate", "Open a saved invoice first "
                                                  "(Invoices tab), then click Duplicate.")
                return
            if self._dirty:
                if not self.save_invoice():
                    return
            self.duplicate_invoice(self.current_id)

        def invoice_deleted(self, invoice_id):
            if self.current_id == invoice_id:
                self.reset_form()

        def invoice_changed_elsewhere(self, invoice_id):
            """An IRN / e-way record changed in another tab: refresh the entry screen if it shows that invoice."""
            if self.current_id == invoice_id and not self._dirty:
                self._update_status_label()
                self._refresh_preview()

        def save_invoice(self):
            try:
                inv_id, no = self.service.save_invoice(self.collect(), self.current_id)
            except ValidationError as exc:
                self._show_validation(exc)
                return False
            except Exception as exc:
                log_error(self.service.paths, traceback.format_exc())
                QtWidgets.QMessageBox.critical(self, "Save failed", "The invoice could not be saved:\n%s" % exc)
                return False
            self.current_id = inv_id
            self._loading = True
            self.ed_no.setText(no)
            self._loading = False
            self._dirty = False
            self.refresh_reference_data()
            self._update_title()
            self._refresh_preview()
            self._update_status_label()
            self.statusBar().showMessage("Invoice %s saved." % no, 5000)
            return True

        def _make_pdf(self, invoice_id):
            try:
                return self.service.export_pdf(invoice_id)
            except Exception as exc:
                log_error(self.service.paths, traceback.format_exc())
                QtWidgets.QMessageBox.critical(self, "PDF failed", "The PDF could not be created:\n%s" % exc)
                return None

        def _saved_pdf(self):
            """Save (so DB, PDF and print always agree) then build the PDF."""
            if not self.save_invoice():
                return None
            return self._make_pdf(self.current_id)

        def _pdf_prompt(self, path):
            box = QtWidgets.QMessageBox(self)
            box.setWindowTitle("PDF exported")
            box.setText("Invoice PDF saved to:\n%s" % path)
            open_btn = box.addButton("Open PDF", QtWidgets.QMessageBox.AcceptRole)
            box.addButton(QtWidgets.QMessageBox.Close)
            box.exec()
            if box.clickedButton() is open_btn:
                self._open_url(QtCore.QUrl.fromLocalFile(path))

        def export_pdf(self):
            path = self._saved_pdf()
            if path:
                self._pdf_prompt(path)

        def export_pdf_for(self, invoice_id):
            path = self._make_pdf(invoice_id)
            if path:
                self._pdf_prompt(path)

        def print_invoice(self):
            path = self._saved_pdf()
            if path:
                try:
                    msg = self.service.print_pdf(path)
                    self.statusBar().showMessage(msg, 8000)
                except RuntimeError as exc:
                    QtWidgets.QMessageBox.warning(self, "Print", str(exc))

        def _target(self, invoice_id):
            """Invoice id to act on: the one given, else the one on screen (saved first)."""
            if invoice_id is not None:
                return invoice_id
            if not self.save_invoice():
                return None
            return self.current_id

        def send_whatsapp(self, invoice_id=None):
            i = self._target(invoice_id)
            if i is None:
                return
            path = self._make_pdf(i)
            if not path:
                return
            try:
                link, _msg = self.service.whatsapp_link(i)
            except ValidationError as exc:
                QtWidgets.QMessageBox.warning(self, "WhatsApp", _validation_text(exc))
                return
            copy_file_to_clipboard(path)
            self._open_url(link)
            self._open_url(QtCore.QUrl.fromLocalFile(os.path.dirname(path)))
            QtWidgets.QMessageBox.information(
                self, "WhatsApp",
                "WhatsApp is opening with the message typed in for the customer.\n\n"
                "The invoice PDF (%s) has been COPIED. Click in the WhatsApp message box, press Ctrl+V, "
                "check the preview and press Send.\n\n"
                "WhatsApp does not let any program attach a file by itself. If Ctrl+V does not work, drag the "
                "PDF from the folder that opened, or use the paperclip." % os.path.basename(path))

        def send_email(self, invoice_id=None):
            i = self._target(invoice_id)
            if i is None:
                return
            path = self._make_pdf(i)
            if not path:
                return
            EmailDialog(self.service, i, path, self._open_url, self).exec()

        def record_payment(self, invoice_id=None):
            i = self._target(invoice_id)
            if i is None:
                return
            if PaymentDialog(self.service, i, self).exec() == QtWidgets.QDialog.Accepted:
                self._update_status_label()
                self.statusBar().showMessage("Payment recorded.", 5000)

        def discount_all(self):
            text, ok = QtWidgets.QInputDialog.getText(self, "Discount", "Discount % to apply to every item row "
                                                      "(0 to remove):", text="0")
            if not ok:
                return
            text = text.strip() or "0"
            if not is_number(text) or not (0 <= D(text) <= 100):
                QtWidgets.QMessageBox.warning(self, "Discount", "Enter a number between 0 and 100.")
                return
            self.table.apply_discount_to_all("" if D(text) == 0 else text)

        def search_invoices(self):
            self.show_tab("Invoices")
            p = self.panels["Invoices"]
            p.text.setFocus()
            p.text.selectAll()

        def delete_invoice(self):
            if self.current_id is None:
                QtWidgets.QMessageBox.information(
                    self, "Delete", "This invoice is not saved yet.\nUse the Invoices tab to find a saved invoice "
                                    "to delete, or Clear to empty this form.")
                return
            if QtWidgets.QMessageBox.question(
                    self, "Delete invoice", "Permanently delete invoice %s?\nIts payments are deleted too. This "
                    "cannot be undone." % self.ed_no.text(), QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes:
                try:
                    self.service.delete_invoice(self.current_id)
                except ValidationError as exc:
                    self._show_validation(exc)
                    return
                self.statusBar().showMessage("Invoice deleted.", 5000)
                self.reset_form()

        def clear_form(self):
            if self._has_content() and QtWidgets.QMessageBox.question(
                    self, "Clear", "Clear all customer and item entries on this form?",
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                return
            self._loading = True
            self._blank_form_fields()
            self.table.clear_all()
            self._loading = False
            self._dirty = self.current_id is not None
            self._update_totals()
            self._refresh_preview()
            self._update_title()

        def delete_row(self):
            if self.table.currentRow() < 0:
                QtWidgets.QMessageBox.information(self, "Delete Row", "Click a row first.")
                return
            self.table.delete_current_row()

        def backup_data(self, heading=None):
            dlg = BackupDialog(self.service, self, heading)
            ok = dlg.exec() == QtWidgets.QDialog.Accepted
            if ok and self.current_tab_name() == "Backup & Restore":
                self.panels["Backup & Restore"].refresh()
            return dlg.result_path if ok else None

        def restore_data(self):
            fn, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Select backup file to restore", self.service.paths.backup_dir,
                "SQLite Database (*.db *.sqlite);;All files (*)")
            if not fn:
                return
            ok, msg = self.service.validate_backup(fn)
            if not ok:
                QtWidgets.QMessageBox.critical(self, "Cannot restore", msg)
                return
            if QtWidgets.QMessageBox.warning(
                    self, "Confirm restore",
                    "Restoring will REPLACE all current invoices, customers, items, payments and settings with "
                    "the contents of:\n\n%s\n\nA backup of your current data is taken automatically first.\n\n"
                    "Continue?" % fn, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                return
            try:
                safety = self.service.restore_backup(fn)
            except BackupError as exc:
                QtWidgets.QMessageBox.critical(self, "Restore failed", str(exc))
                return
            self.reset_form()
            self.panels["Settings"].refresh()
            QtWidgets.QMessageBox.information(
                self, "Restore complete", "Data restored successfully.\n\nYour previous data was saved to:\n%s" % safety)

        def manage_items(self):
            self.show_tab("Items")

        def show_about(self):
            QtWidgets.QMessageBox.about(
                self, "About " + APP_NAME,
                "<b>%s</b><br>Version %s<br><br>Data folder:<br>%s<br><br>"
                "Built with Qt for Python (PySide6), licensed under the LGPL v3 (qt.io/licensing), "
                "and ReportLab (BSD licence)." % (APP_NAME, APP_VERSION, html.escape(self.service.paths.root)))

        def open_settings(self, first_run=False):
            self.show_tab("Settings")
            self.panels["Settings"].welcome.setVisible(bool(first_run))

        # ---- exit with backup reminder
        def closeEvent(self, event):
            if self._force_close:
                self._finish(event)
                return
            if not self.confirm_discard():
                event.ignore()
                return
            ans = QtWidgets.QMessageBox.question(
                self, "Exit", "Do you want to take a backup before exiting?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No | QtWidgets.QMessageBox.Cancel,
                QtWidgets.QMessageBox.Yes)
            if ans == QtWidgets.QMessageBox.Cancel:
                event.ignore()
            elif ans == QtWidgets.QMessageBox.Yes:
                if self.backup_data("Back up before exiting"):
                    self._finish(event)
                else:
                    event.ignore()          # backup dialog cancelled -> stay in the application
            else:
                self._finish(event)

        def _finish(self, event):
            try:
                self.service.db.close()
            except Exception:
                pass
            event.accept()


# ==========================================================================
#  SECTION 7 - SELF-TEST (no GUI; usable on the installed .exe too)
# ==========================================================================

def run_selftest(paths):
    """Exercise DB create/CRUD/backup/restore/PDF in the REAL data folders using a throw-away DB file."""
    lines = []
    ok_all = True

    def check(label, cond, extra=""):
        nonlocal ok_all
        ok_all &= bool(cond)
        lines.append("%s  %s %s" % ("PASS" if cond else "FAIL", label, extra))

    test_db = os.path.join(paths.db_dir, "selftest_tmp.db")
    made = []
    try:
        if os.path.exists(test_db):
            os.remove(test_db)
        check("data folder writable: " + paths.root, _is_writable_dir(paths.root))
        svc = BillingService(paths, Database(test_db))
        check("database created", os.path.isfile(test_db))
        check("item master seeded", len(svc.list_item_names()) >= len(ITEM_MASTER) - 5,
              "(%d items)" % len(svc.list_item_names()))
        data = {"invoice_no": svc.next_invoice_no(), "invoice_date": date.today().isoformat(), "is_igst": False,
                "customer": {"name": "Self Test", "address": "Addr", "mobile": "9876543210", "gst": ""},
                "shipping": "50", "shipping_gst": "18",
                "lines": [{"name": svc.list_item_names()[0], "qty": "2", "rate": "100", "gst": "3"}]}
        iid, no = svc.save_invoice(data)
        loaded = svc.load_invoice(iid)
        check("invoice saved & reloaded", loaded and loaded["invoice_no"] == no)
        check("shipping saved", loaded and loaded["shipping"] == "50")
        check("rate list loaded", len(svc.get_item_rates("Earrings")) > 5)
        bk = svc.create_backup(prefix="selftest_backup")
        made.append(bk)
        check("backup created", os.path.isfile(bk), bk)
        svc.delete_invoice(iid)
        check("invoice deleted", svc.load_invoice(iid) is None)
        safety = svc.restore_backup(bk)
        made.append(safety)
        check("restore brought invoice back", svc.load_invoice(iid) is not None)
        pdf = svc.export_pdf(iid, os.path.join(paths.pdf_dir, "selftest_invoice.pdf"))
        made.append(pdf)
        check("PDF exported", os.path.getsize(pdf) > 1500, pdf)
        # --- GST features: item code, HSN, discount, payment, e-invoice / e-way JSON, report
        first = svc.list_items()[0]
        check("item codes assigned", bool(first["code"]) and svc.get_item_by_code(first["code"]) is not None)
        gdata = {"invoice_date": date.today().isoformat(), "is_igst": True, "place_of_supply": "29",
                 "customer": {"name": "GST Test", "address": "1 Test Road", "mobile": "9876543210",
                              "gst": "29ABCDE1234F1Z5", "city": "Bengaluru", "pincode": "560001",
                              "state_code": "29", "email": "t@example.com"},
                 "lines": [{"name": first["name"], "qty": "4", "rate": "250", "gst": "3", "disc": "10"}]}
        gid, _gno = svc.save_invoice(gdata)
        gl = svc.load_invoice(gid)
        check("discount and HSN saved", gl["lines"][0]["disc"] == "10" and gl["lines"][0]["hsn"] == "7117")
        svc.add_payment(gid, date.today().isoformat(), "100", "Cash")
        check("payment recorded", svc.invoice_payment_info(gid)["status"] == "Partly paid")
        svc.save_settings({**svc.get_settings(), "gst_no": svc.get_settings()["gst_no"] or "27ABCDE1234F1Z5",
                           "seller_pincode": "400001", "seller_city": "Mumbai"})
        ej = svc.export_einvoice_json([gid], os.path.join(paths.export_dir, "selftest_einv.json"))
        made.append(ej)
        check("e-invoice JSON written", isinstance(json.load(open(ej, encoding="utf-8")), list))
        check("report works", svc.report("gst_rate", "2000-01-01", "2100-01-01")[1] != [])
        rx = svc.export_report_xlsx("monthly", "2000-01-01", "2100-01-01", os.path.join(paths.export_dir, "selftest_rep.xlsx"))
        made.append(rx)
        check("Excel dashboard report written", os.path.getsize(rx) > 3000)
        rp_ = svc.export_report_pdf("monthly", "2000-01-01", "2100-01-01", os.path.join(paths.export_dir, "selftest_rep.pdf"))
        made.append(rp_)
        check("PDF dashboard report written", os.path.getsize(rp_) > 3000)
        gpdf = svc.export_pdf(gid, os.path.join(paths.pdf_dir, "selftest_gst_invoice.pdf"))
        made.append(gpdf)
        check("GST invoice PDF exported", os.path.getsize(gpdf) > 1500)
        svc.db.close()
        # --- login / admin
        test_users = os.path.join(paths.db_dir, "selftest_users.db")
        made.append(test_users)
        au = AuthStore(test_users)
        au.create_user("selftest_admin", "secret1", "admin")
        au.create_user("selftest_user", "secret2", "user", "", date.today().isoformat(),
                       (date.today() + timedelta(days=5)).isoformat())
        check("login accepts valid user", au.authenticate("selftest_user", "secret2")[0] is not None)
        check("login refuses wrong password", au.authenticate("selftest_user", "nope")[0] is None)
        check("login refuses expired user",
              au.authenticate("selftest_user", "secret2", datetime.now() + timedelta(days=9))[0] is None)
        au.close()
    except Exception:
        ok_all = False
        lines.append("FAIL  exception:\n" + traceback.format_exc())
    finally:
        for p in made + [test_db]:
            try:
                os.remove(p)
            except OSError:
                pass
    lines.append("SELF-TEST " + ("PASSED" if ok_all else "FAILED"))
    text = "\n".join(lines)
    try:
        with open(os.path.join(paths.root, "selftest_result.txt"), "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except OSError:
        pass
    return ok_all, text


# ==========================================================================
#  SECTION 8 - ENTRY POINT
# ==========================================================================

def main():
    paths = AppPaths()
    if "--selftest" in sys.argv:
        ok, text = run_selftest(paths)
        try:
            print(text)
        except Exception:
            pass
        sys.exit(0 if ok else 1)

    if not QT_OK:
        print("PySide6 is not installed.  Run:  pip install PySide6 reportlab")
        sys.exit(2)
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE_SHEET)

    def excepthook(et, ev, tb):
        text = "".join(traceback.format_exception(et, ev, tb))
        log_error(paths, text)
        QtWidgets.QMessageBox.critical(None, "Unexpected error",
                                       "Something went wrong:\n%s\n\nDetails were written to:\n%s" % (ev, paths.log_path))
    sys.excepthook = excepthook

    if not REPORTLAB_OK:
        QtWidgets.QMessageBox.critical(None, APP_NAME, "The 'reportlab' package is missing.\nRun: pip install reportlab")
        sys.exit(2)
    try:
        auth = AuthStore(paths.users_db_path)
    except Exception as exc:
        log_error(paths, traceback.format_exc())
        QtWidgets.QMessageBox.critical(None, APP_NAME, "The user database could not be opened:\n%s" % exc)
        sys.exit(3)
    while True:
        if not auth.has_admin():
            user = first_run_admin_setup(auth)
            if user is None:
                sys.exit(0)
        else:
            dlg = LoginDialog(auth)
            if not dlg.exec():
                sys.exit(0)
            user = dlg.user
        try:
            service = BillingService(paths)
        except Exception as exc:
            log_error(paths, traceback.format_exc())
            QtWidgets.QMessageBox.critical(None, APP_NAME, "The database could not be opened:\n%s" % exc)
            sys.exit(3)
        if service.db.recovered_corrupt_file:
            QtWidgets.QMessageBox.warning(
                None, APP_NAME, "The existing database was damaged and has been set aside as:\n%s\n\n"
                "A fresh database was created. Use 'Restore Data' to load your latest backup."
                % service.db.recovered_corrupt_file)
        win = MainWindow(service, auth, user)
        win.show()
        if user["role"] != "admin":
            left = auth.days_left(user)
            if left is not None and left <= 7:
                QtCore.QTimer.singleShot(400, lambda l=left, u=user: QtWidgets.QMessageBox.information(
                    win, APP_NAME, "Your access ends on %s (%d day%s left).\nPlease contact your administrator to "
                    "renew." % (iso_to_display(u["end_date"]), l, "" if l == 1 else "s")))
        if service.get_settings()["setup_done"] != "1":
            QtCore.QTimer.singleShot(300, lambda: win.open_settings(first_run=True))
        app.exec()
        if not win.restart_login:
            break
    sys.exit(0)

if __name__ == "__main__":
    main()
