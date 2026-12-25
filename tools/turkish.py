"""Turkish text for setup.py. Looked up by the English sentence; missing lines fall back to English.

Only setup uses this file. The page, the coach's rules and the other tools stay in English.
"""


def lower(text):
    """Lowercase with Turkish İ/i and I/ı rules."""
    return text.replace('İ', 'i').replace('I', 'ı').lower().replace('\u0307', '')


def parse_lang(text):
    got = lower(str(text or '').strip())
    if got in ('', '1', 'en', 'english', 'englısh', 'ingilizce', 'ing'): return 'en'
    if got in ('2', 'tr', 'türkçe', 'turkce', 'turkish', 'turkısh'): return 'tr'
    return ''


TEXT = {
    # Stages and headings
    'You': 'Sen',
    'Path of Building and the game': 'Path of Building ve oyun',
    'Your character': 'Karakterin',
    'The page and the extras': 'Sayfa ve ekstralar',
    'Step {at} of {total}: {name}': 'Adım {at} / {total}: {name}',
    'Python packages': 'Python paketleri',
    'Path of Building': 'Path of Building',
    'The game': 'Oyun',
    'Reference database': 'Referans veritabanı',
    'The page': 'Sayfa',
    'Imports': 'İçe aktarmalar',
    'The market': 'Pazar',
    'Loot filter': 'Loot filter',
    'Wiki': 'Wiki',
    'Ready': 'Hazır',

    # Prompts and helpers
    'Y/n': 'E/h',
    'y/N': 'e/H',
    'yes': 'evet',
    'no': 'hayır',
    'Please type y or n.': 'Lütfen e veya h yaz.',
    'Which number?': 'Hangi numara?',
    '  (now)': '  (şu anki)',
    'Please type a number from 1 to {n}.': 'Lütfen 1 ile {n} arasında bir sayı yaz.',
    'The file with the answers says nothing about "{key}": {question}': 'Yanıt dosyasında "{key}" için bir şey yazmıyor: {question}',
    'Setup needs somebody who answers its questions. Run it in a terminal.': 'Kurulumun sorularını yanıtlayacak biri gerekiyor. Bir terminalde çalıştır.',
    'The answer "{got}" to "{key}" does not work: {wrong}': '"{key}" için verilen "{got}" yanıtı geçerli değil: {wrong}',

    # Packages
    ' and tzdata': ' ve tzdata',
    'Five small packages are missing: lupa, zstandard, Pillow, segno{tzdata}. They go into the folder .venv right here, nothing else on this PC changes.': 'Beş küçük paket eksik: lupa, zstandard, Pillow, segno{tzdata}. Bunlar doğrudan buradaki .venv klasörüne kurulur, bilgisayardaki başka hiçbir şey değişmez.',
    'Download them from pypi.org, about {mb} MB?': "pypi.org'dan indirilsin mi (yaklaşık {mb} MB)?",
    "Without them Path of Building's calculation cannot run, so setup stops here. Nothing was changed.": 'Bunlar olmadan Path of Building hesaplaması çalışamaz, o yüzden kurulum burada duruyor. Hiçbir şey değiştirilmedi.',
    'Python could not make the folder .venv.': 'Python .venv klasörünü oluşturamadı.',
    'On Debian, Ubuntu and Mint the part for it is a package of its own:  sudo apt install python3-venv': 'Debian, Ubuntu ve Mint sistemlerinde bunun için ayrı bir paket gerekir:  sudo apt install python3-venv',
    'It says: {err}': 'Şöyle dedi: {err}',
    'The packages could not be installed, the reason stands above. Setup can simply run again.': 'Paketler kurulamadı, sebebi yukarıda yazıyor. Kurulumu tekrar çalıştırman yeterli.',
    'Installed.': 'Kuruldu.',

    # You
    'What should the coach call you?': 'Koç sana ne desin?',
    'A name or a nickname, please.': 'Bir isim ya da takma ad yaz lütfen.',
    'another one': 'başka biri',
    'Which AI assistant do you use?': 'Hangi yapay zeka asistanını kullanıyorsun?',
    'How do you play?': 'Nasıl oynuyorsun?',
    'mouse and keyboard': 'fare ve klavye',
    'gamepad': 'gamepad',
    'This PC says it is {clock}. Should the coach go by that?': 'Bu bilgisayar saati {clock} olarak gösteriyor. Koç bunu mu kullansın?',
    'That is not a name of a time zone. Examples: Europe/Paris, America/New_York, Asia/Tokyo.': 'Bu geçerli bir saat dilimi adı değil. Örnekler: Europe/Istanbul, Europe/Paris, America/New_York, Asia/Tokyo.',
    'Your time zone, like Europe/Paris?': 'Saat dilimin nedir (örneğin Europe/Istanbul)?',

    # Path of Building
    'free, about 500 MB from its makers, github.com/PathOfBuildingCommunity': 'ücretsiz, geliştiricilerinden yaklaşık 500 MB, github.com/PathOfBuildingCommunity',
    'Path of Building {version}, {size}.': 'Path of Building {version}, {size}.',
    'Path of Building does the calculating and brings your character here. It is a free program by its community.': 'Hesaplamaları Path of Building yapar ve karakterini buraya getirir. Topluluk tarafından geliştirilen ücretsiz bir programdır.',
    '{path}, version {version}': '{path}, sürüm {version}',
    'another folder': 'başka bir klasör',
    'download a fresh one, only for Wraeclastr ({source})': 'sadece Wraeclastr için temiz bir kopya indir ({source})',
    'I found it here. Which one should I use?': 'Burada buldum. Hangisini kullanayım?',
    'I did not find it on this PC.': 'Bu bilgisayarda bulamadım.',
    'download it for me ({source})': 'benim için indir ({source})',
    'I have it, or I get it myself: I will tell you where': 'Bende var ya da kendim indiririm: yerini göstereceğim',
    'On Linux Path of Building runs with "rusty-path-of-building". Install it first, for example:\n    flatpak install flathub {flatpak}\nor the package rusty-path-of-building of your distribution (only that one can import by itself). Open Path of Building for PoE 2 once, it fetches its own files, then run setup again.': 'Linux\'ta Path of Building "rusty-path-of-building" ile çalışır. Önce onu kur, örneğin:\n    flatpak install flathub {flatpak}\nya da dağıtımının rusty-path-of-building paketini (yalnızca o kendiliğinden içe aktarabilir). Path of Building for PoE 2\'yi bir kez aç, kendi dosyalarını indirsin, sonra kurulumu tekrar çalıştır.',
    'The program is here, but it has not fetched its files yet. Open Path of Building for PoE 2 once and close it, then run setup again. Or:': 'Program burada ama dosyalarını henüz indirmemiş. Path of Building for PoE 2\'yi bir kez açıp kapat, sonra kurulumu tekrar çalıştır. Ya da:',
    'tell me the folder with Launch.lua': 'Launch.lua dosyasının olduğu klasörü yazayım',
    'The folder that holds Launch.lua?': 'Launch.lua dosyasının olduğu klasör?',
    'That does not work: {wrong}.': 'Bu olmadı: {wrong}.',
    'I cannot use {folder}: {wrong}.': '{folder} klasörünü kullanamıyorum: {wrong}.',
    'There are only files in that folder and no program. That is enough to calculate. To import, use your own Path of Building and tell me about its file in player/settings.toml, [pob] answers.': 'Bu klasörde sadece dosyalar var, program yok. Hesaplama için bu yeterli. İçe aktarma için kendi Path of Building programını kullan ve dosya yolunu player/settings.toml içindeki [pob] answers satırına yaz.',
    'Using {folder}, version {version}.': 'Kullanılan: {folder}, sürüm {version}.',
    'That copy belongs to Wraeclastr. When the game gets a patch, may the coach fetch the new version by itself (about 500 MB)?': "Bu kopya Wraeclastr'a ait. Oyuna güncelleme geldiğinde koç yeni sürümü kendiliğinden indirsin mi (yaklaşık 500 MB)?",

    # Paths and game
    'another place, I will type it': 'başka bir yer, kendim yazacağım',
    'do without': 'olmadan devam et',
    'Where?': 'Nerede?',
    'I cannot find that.': 'Bunu bulamadım.',
    'The game writes a text file about areas, levels and deaths. The coach reads it to know where you are, which act you play and when something changed. It only reads: nothing here changes a file of the game, presses a key or looks into its memory.': "Oyun bölgeler, seviyeler ve ölümlerle ilgili bir metin dosyası yazar. Koç bunu okuyarak nerede olduğunu, hangi act'te oynadığını ve ne zaman bir şey değiştiğini anlar. Sadece okur: buradan hiçbir şey oyun dosyalarını değiştirmez, tuşa basmaz ya da oyunun belleğine bakmaz. Oyunun kendi dilini İngilizce bırakman gerekir, çünkü seviyeler ve ölümler bu dosyanın İngilizce kayıtlarından okunur.",
    "May I read the game's log? I found:": 'Oyunun kayıt dosyasını okuyabilir miyim? Şunları buldum:',
    'The log is at {path}.': 'Kayıt dosyası burada: {path}.',
    'I did not find it. Without it the coach goes by your level. Later:  {cmd} setup game': 'Bulamadım. Onsuz koç sadece seviyene göre ilerler. Sonra ayarlamak için:  {cmd} setup game',
    'Fine. Then the coach goes by your level and does not see areas and deaths.': 'Tamam. O zaman koç seviyene göre ilerler; bölgeleri ve ölümleri görmez.',
    'The folder for loot filters:': 'Loot filter klasörü:',

    # Reference database
    'That needs Path of Building first.': 'Önce Path of Building gerekiyor.',
    'I read the passives, gems and items out of Path of Building. Some seconds.': 'Pasifleri, gemleri ve eşyaları Path of Building içinden okuyorum. Birkaç saniye sürer.',
    'Made on your PC from your own Path of Building: passives, gems, bases, modifiers. Some seconds.': 'Bilgisayarında kendi Path of Building kopyandan oluşturuluyor: pasifler, gemler, base eşyalar, modlar. Birkaç saniye sürer.',
    'Ready.': 'Hazır.',

    # Waiting and login
    '{what} (I am watching. Ctrl+C to stop)': '{what} (Bekliyorum. Durdurmak için Ctrl+C)',
    '{name}, level {level} {cls}, {league}': '{name}, seviye {level} {cls}, {league}',
    'This goes by hand, because {why}. Please open Path of Building yourself:\n{steps}\nClose it when setup says it has what it needs.': 'Bu adım elle yapılıyor çünkü: {why}. Path of Building\'i kendin aç lütfen:\n{steps}\nKurulum gerekli bilgileri aldığını söyleyince kapatabilirsin.',
    '  1. Click "New", then "Import/Export Build" at the top left.\n  2. The first time: click "Authorize with Path of Exile" and allow it in your browser. That is the website of the game, and nobody here sees it.': '  1. Sol üstteki "New", ardından "Import/Export Build" düğmesine tıkla.\n  2. İlk seferde: "Authorize with Path of Exile" düğmesine tıkla ve tarayıcında izin ver. Bu oyunun kendi sitesidir, buradan kimse girişini görmez.',
    'Go on later with:  {cmd} setup character': 'Sonra devam etmek için:  {cmd} setup character',
    'The last import in Path of Building is {about}. Is that the one?': 'Path of Building\'deki son içe aktarma: {about}. Bu mu?',
    'Waiting for the list of your characters...': 'Karakter listen bekleniyor...',
    'There is no list of your characters yet. {again}': 'Henüz karakter listen gelmedi. {again}',
    'That was {about}. Is that the one?': 'Gelen karakter: {about}. Bu mu?',
    'The account you logged in with has no character in Path of Exile 2. {again}': 'Giriş yaptığın hesapta Path of Exile 2 karakteri yok. {again}',
    'Which character do you want to be coached?': 'Hangi karakterin için koçluk istiyorsun?',
    'Path of Building asks the server of the game for your characters. It does that in the background, you will not see a window of it. The first time the website of the game opens in your browser: you log in there, and nobody here sees it.': 'Path of Building karakterlerini oyunun sunucusundan ister. Bunu arka planda yapar, pencere görmezsin. İlk seferde tarayıcında oyunun sitesi açılır: oradan giriş yaparsın, buradan kimse bilgilerini görmez.',
    'Go ahead?': 'Devam edeyim mi?',
    'you want it that way': 'böyle istedin',
    'Path of Building is open right now, and two of them would share one login. Please close it, then I go on.': 'Path of Building şu an açık; ikisi aynı anda aynı girişi kullanamaz. Kapatınca devam edeceğim.',
    'Now {name}, with gear, skills and passives.': 'Şimdi {name}: eşyalar, skiller ve pasiflerle birlikte.',
    'Path of Building needs a login first': 'Path of Building önce giriş istiyor',
    '3. Choose {name} from the list and click "Passive Tree and Jewels".': '3. Listeden {name} karakterini seç ve "Passive Tree and Jewels" düğmesine tıkla.',
    'Waiting for {name}...': '{name} bekleniyor...',
    '{name} was not imported yet: {why}. Go on later with:  {cmd} setup character': '{name} henüz içe aktarılamadı: {why}. Sonra devam etmek için:  {cmd} setup character',

    # Character
    'That needs Path of Building and the database first.': 'Önce Path of Building ve veritabanı gerekiyor.',
    'That is {name}, level {level} {cls}. One look at the gear and the skills...': 'Karakterin {name}, seviye {level} {cls}. Eşyalarına ve skillerine bir bakayım...',
    'I know this character from before, with its notes and its build profile.': 'Bu karakteri daha önceden tanıyorum; notları ve build profili duruyor.',
    'There is a build profile already. Draft it again from the gear and skills of now? What you set by hand stays.': 'Zaten bir build profili var. Şu anki eşya ve skillerden yeniden taslak çıkarayım mı? Elle değiştirdiklerin korunur.',
    'This is how I read your build:': 'Buildini şöyle okudum:',
    'Build': 'Build',
    'Act': 'Act',
    'Fights': 'Dövüş tarzı',
    'Main skills': 'Ana skiller',
    'Weapon': 'Silah',
    'Offhand': 'İkinci el',
    'Armour kinds': 'Zırh türü',
    'Damage types': 'Hasar türü',
    'none': 'yok',
    'Does that fit?': 'Bu doğru mu?',
    'What should change?': 'Neyi değiştireyim?',
    '{label}, separated by commas (out of: {items}):': '{label}, virgülle ayırarak (seçenekler: {items}):',
    '{label}, separated by commas, the first one matters most:': '{label}, virgülle ayırarak, en önemlisi ilk sırada:',
    'I only know the words in the list.': 'Sadece listedeki kelimeleri tanıyorum.',
    'One sentence about the build, for the coach:': 'Koç için build hakkında tek bir cümle:',
    'Making the pictures of the tree and measuring the build. About half a minute.': 'Ağaç görsellerini hazırlıyor ve buildi ölçüyorum. Yaklaşık yarım dakika sürer.',
    'Something could not be measured: {trouble}': 'Bir şey ölçülemedi: {trouble}',
    'Measured: {life} Life, {es} Energy Shield. Resistances: {resistances}.': 'Ölçüm: {life} Life, {es} Energy Shield. Dirençler: {resistances}.',
    'All of it is in {path}, a text file you may edit. The notes of the coach about {name} are in the same folder.': 'Hepsi {path} dosyasında; istersen düzenleyebileceğin bir metin dosyası. Koçun {name} hakkındaki notları da aynı klasörde.',
    'You have {count} characters here now. Switch with:  {cmd} play "Name"': 'Burada artık {count} karakterin var. Geçiş için:  {cmd} play "Name"',

    # Display
    'The page shows your next step, what to fix and your defences while you play.': 'Sayfa oynarken sıradaki adımını, düzeltmen gerekenleri ve savunmanı gösterir.',
    'I see {count} screens.': '{count} ekran görüyorum.',
    'I see one screen.': 'Tek ekran görüyorum.',
    'With one screen the page is a small window that stays behind the game. Set the game to "Windowed Fullscreen" to look at it with Alt+Tab, or use your phone.': 'Tek ekranda sayfa oyunun arkasında duran küçük bir pencere olarak açılır. Alt+Tab ile bakmak için oyunu "Windowed Fullscreen" moduna alabilir ya da telefonunu kullanabilirsin.',
    'full screen on the other screen': 'diğer ekranda tam ekran',
    'a small window, always behind the game': 'küçük bir pencere, hep oyunun arkasında',
    'on my phone or tablet': 'telefonumda veya tabletimde',
    'not at all, the chat is enough': 'hiçbiri, sohbet yeterli',
    'Where do you want it?': 'Nerede görmek istersin?',
    'For the phone the page has to answer in your home network, not only on this PC. The link holds a long secret, and without it nobody gets an answer. The link is not encrypted, so use it at home only.': 'Telefondan açabilmek için sayfanın sadece bu bilgisayara değil ev ağına da yanıt vermesi gerekir. Bağlantıda uzun bir gizli anahtar vardır; onsuz kimse yanıt alamaz. Bağlantı şifreli değildir, bu yüzden sadece evde kullan.',
    'Windows will ask once whether Python may use the network: allow "Private networks" only.': 'Windows bir kez Python için ağ izni sorar: yalnızca "Private networks" seçeneğine izin ver.',
    'If you use a firewall, it has to let that port in.': 'Güvenlik duvarı kullanıyorsan bu porta izin vermen gerekir.',
    'Open the page to your home network?': 'Sayfa ev ağına açılsın mı?',
    'Make a new secret? Old links stop working.': 'Yeni bir gizli anahtar oluşturulsun mu? Eski bağlantılar çalışmaz.',
    'Then it stays on this PC, as a small window.': 'Tamam, küçük bir pencere olarak bu bilgisayarda kalır.',
    'Then it stays on this PC.': 'Tamam, bu bilgisayarda kalır.',
    'It is a small window that stays behind the game': 'Oyunun arkasında duran küçük bir pencere olarak açılır',
    'It stays closed': 'Kapalı kalır',
    '{mode}. Somewhere else, or on your phone:  {cmd} setup display': '{mode}. Başka bir yer ya da telefon için:  {cmd} setup display',
    'A soft sound when something needs you?': 'Sana ihtiyaç olduğunda hafif bir ses çalsın mı?',

    # Imports / sync
    'Imports go by hand here: {why}.\nThat is one click in Path of Building ("Import/Export Build") whenever something changed, and the page follows within seconds.': 'Burada içe aktarma elle yapılıyor: {why}.\nBir şey değiştiğinde Path of Building\'de tek tık ("Import/Export Build") yeterli; sayfa saniyeler içinde güncellenir.',
    'While the page is open your character comes in by itself: after a level, a death and in town, in the background. By hand instead:  {cmd} setup sync': 'Sayfa açıkken karakterin arka planda kendiliğinden güncellenir: seviye atlayınca, ölünce ve şehirde. Elle yapmak istersen:  {cmd} setup sync',
    'While the page is open, Path of Building can fetch your character by itself: every five minutes, after a level, a death and in town. It runs in the background without a window, with the login you gave it, and ends with the page.': 'Sayfa açıkken Path of Building karakterini kendiliğinden çekebilir: beş dakikada bir, seviye atlayınca, ölünce ve şehirde. Verdiğin girişle penceresiz olarak arka planda çalışır ve sayfayı kapatınca kapanır.',
    'On Linux this is new and hardly tested. When it does not answer within two minutes, the page says so and imports go by hand.': "Linux'ta bu özellik yeni ve çok az denendi. İki dakika içinde yanıt vermezse sayfa haber verir ve içe aktarma elle yapılır.",
    'Do that?': 'Bunu açayım mı?',

    # Market
    "The coach can search the trade site for an item when you click or ask. It uses the site's own address, which Grinding Gear Games does not offer to tools and their developer rules do not allow. It is slow on purpose, never runs by itself and never buys or writes to anybody. Whether you want that is up to you.": 'Tıkladığında ya da istediğinde koç trade sitesinde eşya arayabilir. Bu özellik Grinding Gear Games\'in araçlara sunmadığı ve geliştirici kurallarının izin vermediği site adresini kullanır. Bilerek yavaştır, asla kendiliğinden çalışmaz, hiçbir şey satın almaz ve kimseye mesaj yazmaz. Açıp açmamak tamamen sana kalmış.',
    'Switch the market hunt on?': 'Pazar aramasını açayım mı?',

    # Loot filter
    'That needs a character first.': 'Önce bir karakter gerekiyor.',
    'No folder for loot filters, so there is nothing to do.': 'Loot filter klasörü yok, yapılacak bir şey yok.',
    "A loot filter that follows {name}? It builds on NeverSink's (free, github.com/NeverSinkDev, 2 MB) and is one new file in the game's folder, yours stay as they are.": "{name} karakterini takip eden bir loot filter ister misin? NeverSink'in filtresi üzerine kurulur (ücretsiz, github.com/NeverSinkDev, 2 MB) ve oyun klasörüne tek bir yeni dosya ekler; seninkiler olduğu gibi kalır.",
    'Fine. Later:  {cmd} setup filter': 'Tamam. Sonra için:  {cmd} setup filter',
    "Your loot filter builds on NeverSink's (free, MIT licence). Download it from github.com/NeverSinkDev, about 2 MB?": "Loot filter'ın NeverSink'in filtresi üzerine kurulur (ücretsiz, MIT lisansı). github.com/NeverSinkDev adresinden indirilsin mi (yaklaşık 2 MB)?",
    'Fine. Later:  {cmd} filter --get': 'Tamam. Sonra için:  {cmd} filter --get',
    'That did not work ({err}). Try again later:  {cmd} filter --get': 'Olmadı ({err}). Sonra tekrar dene:  {cmd} filter --get',
    'Write a filter for {name} into the folder of the game? It is one new file, your own filters stay as they are.': '{name} için oyunun klasörüne bir filter yazılsın mı? Tek bir yeni dosya olur, kendi filtrelerin olduğu gibi kalır.',
    'In the game: Options, Game, Item Filter, then choose "{title}".': 'Oyunda: Options, Game, Item Filter menüsünden "{title}" seçeneğini seç.',

    # Wiki
    'An offline copy of the wiki, so that the coach looks things up instead of guessing? {mb} MB from poe2wiki.net, about {minutes} minutes in the background while you play.': 'Koçun tahmin etmek yerine kontrol etmesi için çevrimdışı bir wiki kopyası ister misin? poe2wiki.net adresinden {mb} MB; sen oynarken arka planda yaklaşık {minutes} dakika sürer.',
    'Fine. Later:  {cmd} setup wiki': 'Tamam. Sonra için:  {cmd} setup wiki',
    'The copy is there. Only what changed:  {cmd} wiki --update': 'Kopya zaten var. Sadece değişenler için:  {cmd} wiki --update',
    'An offline copy of the PoE 2 wiki lets the coach look things up without guessing. www.poe2wiki.net, about {pages} pages, {mb} MB. It takes about {minutes} minutes, because I ask slowly, and it runs in the background.': 'PoE 2 wikisinin çevrimdışı kopyası sayesinde koç tahmin etmeden bilgiye bakar. www.poe2wiki.net, yaklaşık {pages} sayfa, {mb} MB. Yavaş istediğim için yaklaşık {minutes} dakika sürer ve arka planda çalışır.',
    'Get it now?': 'Şimdi indirilsin mi?',
    'Fine. Later:  {cmd} wiki --download': 'Tamam. Sonra için:  {cmd} wiki --download',
    'The wiki is on its way. If this PC goes to sleep, the same command goes on where it stopped.': 'Wiki indiriliyor. Bilgisayar uykuya geçerse aynı komut kaldığı yerden devam eder.',
    'The wiki is on its way, in the background.': 'Wiki arka planda indiriliyor.',

    # Ready / coach
    'Your settings are saved. The coach still needs a character:  {cmd} setup character': 'Ayarların kaydedildi. Koçun hala bir karaktere ihtiyacı var:  {cmd} setup character',
    'Open this folder in Claude Code (the desktop app, or "claude" in a terminal)': 'Bu klasörü Claude Code içinde aç (masaüstü uygulaması ya da terminalde "claude")',
    'Open this folder in Codex (the app, or "codex" in a terminal)': 'Bu klasörü Codex içinde aç (uygulama ya da terminalde "codex")',
    'Open a terminal in this folder, type "gemini"': 'Bu klasörde bir terminal aç ve "gemini" yaz',
    'Open this folder in Antigravity': 'Bu klasörü Antigravity içinde aç',
    'Open this folder with your assistant, tell it to read AGENTS.md': 'Bu klasörü asistanınla aç ve AGENTS.md dosyasını okumasını söyle',
    'All set, {name}. Now you play:': 'Her şey hazır, {name}. Şimdi oyun zamanı:',
    'Start Path of Exile 2.': 'Path of Exile 2\'yi başlat.',
    '{how} and say hi:': '{how} ve selam ver:',
    'Ask it things like:  what now?   should I wear this? (with a picture of the item)   which passive is next?': 'Şunları sorabilirsin:  what now?   should I wear this? (eşyanın ekran görüntüsüyle)   which passive is next?',
    'The page opens by itself when you play. By hand: double click {script}.': 'Oynarken sayfa kendiliğinden açılır. Elle açmak için: {script} dosyasına çift tıkla.',
    'The link for your phone:  {cmd} display --link': 'Telefonun için bağlantı:  {cmd} display --link',
    'Changed your mind about something?  {cmd} setup': 'Bir konuda fikrini mi değiştirdin?  {cmd} setup',
    'Do you want to see the page now?': 'Sayfayı şimdi görmek ister misin?',
    'It is open. The first time it explains itself.': 'Açıldı. İlk açılışta kendini kısaca tanıtır.',
    'It did not come up. What went wrong stands in {log}': 'Açılamadı. Sorunun detayı burada: {log}',

    # Greeting and main
    """
A coach for Path of Exile 2 that sits next to you while you play.

In about five minutes:
  1. You: what to call you, and which AI assistant you use
  2. Path of Building and the game: I look for both on this PC
  3. Your character: you log in on the website of the game, and it comes in by itself
  4. The page that shows your next step while you play

Every download asks first. Nothing here plays for you, and nobody here sees your login.
In a question, Enter takes what stands in [brackets].""": """
Oynarken yanında oturan bir Path of Exile 2 koçu.

Yaklaşık beş dakikada:
  1. Sen: sana ne diyeceğim ve hangi yapay zeka asistanını kullandığın
  2. Path of Building ve oyun: ikisini de bu bilgisayarda ben ararım
  3. Karakterin: oyunun sitesinden giriş yaparsın, karakterin kendiliğinden gelir
  4. Oynarken sıradaki adımını gösteren sayfa

Her indirme için önce sorarım. Buradan hiçbir şey senin yerine oynamaz ve kimse girişini görmez.
Sorularda Enter, [köşeli parantez] içindeki varsayılanı seçer.""",
    'I do not know the part {part}. The parts: {parts}': '"{part}" adlı bölümü tanımıyorum. Bölümler: {parts}',
    'Enter keeps what stands in [brackets].': 'Enter, [köşeli parantez] içindeki değeri korur.',
    'How do you want to do this?': 'Bunu nasıl yapmak istersin?',
    'The quick way: a handful of questions, and I pick what suits most players. You can change all of it later.': 'Hızlı yol: birkaç soru sorarım, geri kalanı çoğu oyuncu için uygun şekilde seçerim. Hepsini sonradan değiştirebilirsin.',
    'Every question.': 'Tüm sorular.',
    'Still open: {open}. Everything else is saved. Go on with:  {cmd} setup {parts}': 'Hala açık: {open}. Geri kalan tüm ayarlar kaydedildi. Devam etmek için:  {cmd} setup {parts}',
    'Stopped. What was answered is saved, run it again to go on.': 'Durduruldu. Yanıtladıkların kaydedildi; devam etmek için tekrar çalıştır.',
}


def translate(text, **values):
    out = TEXT.get(text, text)
    return out.format(**values) if values else out
