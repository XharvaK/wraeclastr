#!/usr/bin/env python3
"""A Path of Building code of the character, for a friend who wants to look at it.

  coach.py share          writes "<name> build code.txt" into the player folder, from the last import

The friend opens Path of Building for PoE2, Import/Export Build, and pastes the whole text. Nothing is sent anywhere: the player passes
the file on. What Path of Building remembers about the account stays out of the code. The name of the character is in it.
"""
import base64, os, sys, xml.etree.ElementTree as ET, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, engine, imports, now  # noqa: E402


def code(source, act):
    """(the text to paste, the build as XML)."""
    r = engine.run(source, act, [['xml', 'save']])
    xml = (r.get('xml') or '').encode('utf-8')
    if not xml: raise engine.Trouble(r['trouble'].get('xml') or 'no answer')
    return base64.urlsafe_b64encode(zlib.compress(xml, 9)).decode(), ET.fromstring(xml)


def main(argv=None):
    core.utf8()
    if '-h' in (argv or []) or '--help' in (argv or []): return print(__doc__)
    source = imports.newest()
    if not source: raise SystemExit(core.NOT_READY)
    try: text, build = code(source, now.where()[0])
    except engine.Trouble as e: raise SystemExit(f'Path of Building could not write the build: {e}')
    out = os.path.join(core.PLAYER, f'{core.safe_name(core.character())} build code.txt'); core.write_text(out, text)
    b, spec = build.find('Build'), build.find('Tree/Spec')
    print(f"{out}\n{len(text)} characters. {b.get('className')}, {b.get('ascendClassName')}, level {b.get('level')}: {len(build.findall('Items/Item'))} items, {len((spec.get('nodes') or '').split(','))} passives, {len(build.findall('.//Skills//Skill'))} skill groups.")


if __name__ == '__main__': main()
