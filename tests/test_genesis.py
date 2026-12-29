"""The Genesis Tree in the reference database: read from rows as the wiki gives them, nothing goes online."""
import genesis, pytest, reference, wiki


def row(i, name, text='', links='', notable='0', option='0'):
    return {'title': {'id': 'BrequelTree' + i, 'name': name, 'is notable': notable, 'is multiple choice option': option, 'stat text': text, 'connections': ','.join('BrequelTree' + x for x in links.split()) or None}}


ROWS = [row('CurrencySlot', 'Currency Womb', links='Currency1_ CurrencyStartNode'), row('Currency1_', 'Catalyst Chance', '15% chance for [[Item|Birthed Currency]] to be a Catalyst', 'Currency2'),
        row('Currency2', 'Catalyst Chance', '15% chance&lt;br&gt;to be a Catalyst', 'Currency1_ Currency3__'), row('Currency3__', 'Forgo the Flesh', 'Birthed Items cannot be', 'Currency2', notable='1'),
        row('Currency3a', 'Forgo the Flesh: Flesh Catalysts', 'Cannot Birth Flesh Catalysts', option='1'), row('Currency3b_', 'Forgo the Flesh: Xoph&#039;s Catalysts', "Cannot Birth Xoph's Catalysts", option='1'),
        row('Currency4', 'Only the Best', "Items are of ''Xoph''&lt;br&gt;Double when&lt;br&gt;Birthing Orbs", 'Currency3__', notable='1'), row('Currency9', 'Left Over', 'Nobody can take this'),
        *(row(f'{w}Slot', f'{w} Womb', links=f'{w}1') for w in ('Amulets', 'Rings', 'Belts')), *(row(f'{w}1', 'Modifier Level', 'Minimum Modifier Level 20') for w in ('Amulets', 'Rings', 'Belts'))]


@pytest.fixture
def tree(monkeypatch, tmp_path):
    monkeypatch.setattr(genesis, 'FILE', str(tmp_path / 'genesis.json')); monkeypatch.setattr(genesis.core, 'WIKI', str(tmp_path)); monkeypatch.setattr(genesis, '_kept', {})
    monkeypatch.setattr(wiki, 'get', lambda p: {'cargoquery': ROWS[int(p['offset']):]})
    genesis.update(lambda s: None)
    return genesis


def test_the_way_and_the_choices(tree, capsys):
    tree.show('currency'); out = capsys.readouterr().out
    assert 'Lavish' in out and "3  Forgo the Flesh [notable]: Birthed Items cannot be (choose one: Flesh Catalysts, Xoph's Catalysts)" in out and '4  Only the Best [notable]: Items are of Xoph; Double when Birthing Orbs' in out
    assert 'Left Over' not in out and tree.search('left over') == []
    assert tree.way(tree.search('forgo')[0]) == '3 points: 2x Catalyst Chance, then Forgo the Flesh'
    assert tree.nodes()['BrequelTreeCurrency2']['stats'] == ['15% chance to be a Catalyst'] and [tree.nodes()[i]['name'] for i in tree.search("xoph's")] == ['Forgo the Flesh']


def test_the_database_finds_them(tree, capsys):
    reference.main(['search', 'forgo the', '--kind', 'genesis']); reference.main(['path', 'Forgo the Flesh'])
    out = capsys.readouterr().out; assert out.count('[Genesis Tree, currency womb] Forgo the Flesh') == 2 and '3 points' in out
    with pytest.raises(SystemExit): tree.show('helmet')


def test_half_an_answer_does_not_replace_a_whole_one(tree, monkeypatch):
    before = dict(tree.nodes()); monkeypatch.setattr(wiki, 'get', lambda p: {'cargoquery': ROWS[:4]})
    tree.update(lambda s: None); assert tree.nodes() == before


def test_without_it_the_rest_still_works(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(genesis, 'FILE', str(tmp_path / 'no.json'))
    assert genesis.search('catalyst') == []
    with pytest.raises(SystemExit, match='wiki --update'): genesis.show('currency')
