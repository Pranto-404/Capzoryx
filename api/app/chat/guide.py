"""How-to guide for every Capzoryx feature, in English, Banglish and Bangla.

`match` finds the feature a how-to question is about; `GUIDE[key]` holds the answer and the app page to open. The
web assistant shows an "Open …" button for the page; chat apps get the path in words.
"""
import re

HOW_WORDS = re.compile(r'\b(?:how|where|what is|what are|what does|why|can (?:i|my|a)|delete my|kivabe|kibhabe|kemne|kemone|kothay|koi|ki|'
                       r'keno|shikhao|bujhiye|explain)\b|কীভাবে|কিভাবে|কোথায়|কোথায়|(?<![ঀ-৿])(?:কী|কি)|কেন|বুঝিয়ে|বুঝিয়ে', re.I)
HOWTO = re.compile(HOW_WORDS.pattern + r'|\b(?:korbo|kori|korte|chai|nibo|diye|kaj kore|likhe d(?:ao|in|en))\b|লিখে (?:দাও|দিন)|[?？]|করব|চাই', re.I)
GENERIC = ('add_record', 'invoices')  # broad guides lose ties to specific ones such as voice or khata

# key: (keywords, page, {lang: answer})
GUIDE = {
    'add_record': (('add', 'record', 'entry', 'entri', 'likhbo', 'jog', 'expense', 'income', 'এন্ট্রি', 'যোগ'), 'Data', {
        'en': 'Open Add records. Type it like a message ("Received 500 from Rahim"), take a photo of the bill, or use the form; check the draft and press Save.',
        'bl': 'Add records page-e jan. Message-er moto likhun ("Rahim theke 500 pelam"), biller chhobi tulun, ba form puron korun; draft dekhe Save chapun.',
        'bn': 'Add records পেজে যান। মেসেজের মতো লিখুন ("রহিম থেকে ৫০০ পেলাম"), বিলের ছবি তুলুন বা ফর্ম পূরণ করুন; ড্রাফট দেখে Save চাপুন।'}),
    'scan_bill': (('photo', 'chobi', 'chhobi', 'scan', 'camera', 'receipt', 'ছবি', 'স্ক্যান'), 'Data', {
        'en': 'In Add records choose Scan a bill and take a clear photo. Capzoryx reads the supplier, number, dates and total on your device; check them before saving.',
        'bl': 'Add records-e Scan a bill chepe porishkar chhobi tulun. Supplier, number, tarikh ar mot taka phone-ei pora hoy; save-er age mile nin.',
        'bn': 'Add records-এ Scan a bill চেপে পরিষ্কার ছবি তুলুন। সাপ্লায়ার, নম্বর, তারিখ আর মোট টাকা ফোনেই পড়া হয়; সেভের আগে মিলিয়ে নিন।'}),
    'khata': (('khata', 'notebook', 'khatar', 'page', 'pata', 'খাতা'), 'Data', {
        'en': 'In Add records choose Photograph a khata page. Each row is read and shown for review; confirm the rows you want to save.',
        'bl': 'Add records-e "Photograph a khata page" chepe khatar pata-r chhobi tulun. Proti line dekhabe; jegula thik, segula save korun.',
        'bn': 'Add records-এ "Photograph a khata page" চেপে খাতার পাতার ছবি তুলুন। প্রতিটি লাইন দেখাবে; যেগুলো ঠিক, সেগুলো সেভ করুন।'}),
    'voice': (('voice', 'mic', 'bole', 'kotha', 'dictate', 'speech', 'ভয়েস', 'বলে'), 'Data', {
        'en': 'In Add records press the microphone and say the payment, for example "Rahman ke 5000 dilam". You can download an offline speech pack for Bangla or English.',
        'bl': 'Add records-e microphone chepe bolun, jemon "Rahman ke 5000 dilam". Net chhara bolar jonno Bangla ba English offline speech pack namate paren.',
        'bn': 'Add records-এ মাইক্রোফোন চেপে বলুন, যেমন "রহমানকে ৫০০০ দিলাম"। নেট ছাড়া বলার জন্য বাংলা বা ইংরেজি অফলাইন স্পিচ প্যাক নামাতে পারেন।'}),
    'invoices': (('invoice', 'invoices', 'bill', 'bills', 'due', 'supplier', 'বিল', 'ইনভয়েস'), 'Invoices', {
        'en': 'Bills to pay lists every unpaid supplier bill with its due date. Add a bill in Add records; to pay one, open it and press Prepare payment for approval.',
        'bl': 'Bills to pay page-e shob baki supplier bill ar tar tarikh ache. Notun bill Add records theke jog korun; dite chaile bill khule Prepare payment chapun.',
        'bn': 'Bills to pay পেজে সব বাকি সাপ্লায়ার বিল আর তার তারিখ আছে। নতুন বিল Add records থেকে যোগ করুন; দিতে চাইলে বিল খুলে Prepare payment চাপুন।'}),
    'approval': (('approve', 'approval', 'approver', 'onumodon', 'অনুমোদন'), 'Approvals', {
        'en': 'Open Approvals and choose Review and decide. If you work alone you approve your own payments after ticking that you checked them; once you invite an approver (Settings → Sharing), only they can approve. Approving records the payment; it never sends money.',
        'bl': 'Approvals-e giye Review and decide chapun. Apni eka kaj korle nije check kore tick diye approve korte parben; Settings → Sharing theke approver invite korle tokhon shudhu tini approve korben. Approve korle shudhu hisab-e lekha hoy, taka jay na.',
        'bn': 'Approvals-এ গিয়ে Review and decide চাপুন। আপনি একা কাজ করলে নিজে যাচাই করে টিক দিয়ে অনুমোদন করতে পারবেন; Settings → Sharing থেকে approver আমন্ত্রণ করলে তখন শুধু তিনিই অনুমোদন করবেন। অনুমোদনে শুধু হিসাবে লেখা হয়, টাকা যায় না।'}),
    'counter': (('counter', 'cash sale', 'soundbox', 'announce', 'home money', 'ghorer', 'কাউন্টার', 'ঘরের'), 'Counter', {
        'en': 'Open Shop counter and tap the notes when someone pays; the phone says the amount aloud and the sale goes into your books. Switch to Home money to write down what you take home.',
        'bl': 'Shop counter khule keu taka dile note-gula chapun; phone taka-r poriman bole dey ar bikri hisab-e jay. Ghore neya taka Home money-te likhun.',
        'bn': 'Shop counter খুলে কেউ টাকা দিলে নোটগুলো চাপুন; ফোন টাকার পরিমাণ বলে দেয় আর বিক্রি হিসাবে যায়। ঘরে নেওয়া টাকা Home money-তে লিখুন।'}),
    'goals': (('goal', 'goals', 'box', 'boxes', 'save', 'saving', 'jomano', 'jomabo', 'jomar', 'baksho', 'বাক্স', 'লক্ষ্য', 'জমাব', 'জমানো'), 'Goals', {
        'en': 'Open Goal boxes, name what you are saving for and its price, then put money in. The box shows the date it fills at your weekly amount. The money stays in your cash; the box only marks it.',
        'bl': 'Goal boxes khule ki kinben ar dam likhun, tarpor taka rakhun. Proti shoptahe koto rakhle kobe bhorbe ta dekhabe. Taka apnar cash-ei thake, box shudhu alada kore dekhay.',
        'bn': 'Goal boxes খুলে কী কিনবেন আর দাম লিখুন, তারপর টাকা রাখুন। সপ্তাহে কত রাখলে কবে ভরবে তা দেখাবে। টাকা আপনার নগদেই থাকে, বাক্স শুধু আলাদা করে দেখায়।'}),
    'stock': (('stock', 'shelf', 'refill', 'inventory', 'maal', 'স্টক', 'মাল'), 'Stock', {
        'en': 'Open Stock and add an item with how much is left. It shows how many days each item lasts. Press Can I refill? to see if the next 30 days can carry the order.',
        'bl': 'Stock page-e item ar koto baki ache likhun. Kon maal koto din cholbe dekhabe. Can I refill? chaple agami 30 diner cash order-ta nite parbe kina bole dey.',
        'bn': 'Stock পেজে আইটেম আর কত বাকি আছে লিখুন। কোন মাল কত দিন চলবে দেখাবে। Can I refill? চাপলে আগামী ৩০ দিনের নগদ অর্ডারটা নিতে পারবে কি না বলে দেয়।'}),
    'loans': (('loan', 'loans', 'rin', 'murabaha', 'lender', 'interest', 'sud', 'ঋণ', 'লোন', 'সুদ'), 'Financing', {
        'en': 'Open Loans and enter each offer you received. Capzoryx shows the true yearly cost with fees and whether your cash flow can carry the instalments.',
        'bl': 'Loans page-e pawa offer-gula likhun. Fee shoho ashol bochhorik khoroch ar apnar cash-flow kisti tante parbe kina, Capzoryx dekhabe.',
        'bn': 'Loans পেজে পাওয়া অফারগুলো লিখুন। ফি সহ আসল বার্ষিক খরচ আর আপনার নগদ প্রবাহ কিস্তি টানতে পারবে কি না, Capzoryx দেখাবে।'}),
    'passport': (('passport', 'qr', 'verify', 'পাসপোর্ট'), 'Passport', {
        'en': 'A cash-flow passport is a signed summary of your cash flow that a lender can verify by QR. Make it on the Passport page; it expires and you can revoke it anytime.',
        'bl': 'Cash-flow passport holo apnar nogod probaher ekta signed shar-shonkhep, ja lender QR diye jachai korte pare. Passport page theke banan; meyad ache, jokhon khushi batil korte paren.',
        'bn': 'ক্যাশ-ফ্লো পাসপোর্ট হলো আপনার নগদ প্রবাহের একটি স্বাক্ষরিত সারসংক্ষেপ, যা ঋণদাতা QR দিয়ে যাচাই করতে পারেন। Passport পেজ থেকে বানান; মেয়াদ আছে, যখন খুশি বাতিল করতে পারেন।'}),
    'collection': (('collection', 'collect', 'aday', 'tola', 'gap', 'shortfall', 'ghatti', 'আদায়', 'ঘাটতি'), 'Cash flow', {
        'en': 'In Look ahead, Plan early collections compares up to three customer payments to close a cash gap. Accepting a plan creates collection tasks.',
        'bl': 'Look ahead page-e "Plan early collections" cash-er ghatti mitate tin-ta porjonto customer payment age tulte tulona kore. Plan nile collection task toiri hoy.',
        'bn': 'Look ahead পেজে "Plan early collections" নগদ ঘাটতি মেটাতে তিনটি পর্যন্ত গ্রাহকের পেমেন্ট আগে তোলার তুলনা করে। পরিকল্পনা নিলে আদায়ের কাজ তৈরি হয়।'}),
    'reminder': (('reminder', 'remind', 'tagada', 'tagid', 'chaoar', 'chawar', 'তাগাদা', 'চাওয়ার', 'চাওয়ার', 'রিমাইন্ডার'), 'Customers', {
        'en': 'On the Customers page, open the due and press Draft reminder. Capzoryx writes a polite message in the customer\'s language; you send it yourself by WhatsApp or SMS.',
        'bl': 'Customers page-e baki khule Draft reminder chapun. Capzoryx bhodro bhashay message likhe dey; apni nije WhatsApp ba SMS-e pathan.',
        'bn': 'Customers পেজে গ্রাহকের বাকি খুলে Draft reminder চাপুন। Capzoryx ভদ্র ভাষায় মেসেজ লিখে দেয়; আপনি নিজে WhatsApp বা SMS-এ পাঠান।'}),
    'payroll': (('payroll', 'salary', 'salaries', 'beton', 'bonus', 'bonas', 'employee', 'staff', 'payslip', 'karmochari', 'kormochari', 'বেতন', 'বোনাস', 'কর্মচারী', 'স্টাফ'), 'Payroll', {
        'en': 'Open Salaries → Add employee for each person. Pay salaries pays everyone due for the month, and Give a bonus pays selected people. Press Invite link next to an employee and send it; they choose their own username and password and see only their own payslips.',
        'bl': 'Salaries → Add employee diye protiti karmi jog korun. Pay salaries chaple oi maser sobar beton hoy, Give a bonus diye bachai kora lokder bonus din. Karmir pashe Invite link chepe link-ta pathan; uni nijer username o password diye shudhu nijer payslip dekhben.',
        'bn': 'Salaries → Add employee দিয়ে প্রত্যেক কর্মী যোগ করুন। Pay salaries চাপলে ওই মাসের সবার বেতন হয়, Give a bonus দিয়ে বাছাই করা কর্মীদের বোনাস দিন। কর্মীর পাশে Invite link চেপে লিংকটি পাঠান; তিনি নিজের ইউজারনেম ও পাসওয়ার্ড দিয়ে শুধু নিজের পে-স্লিপ দেখবেন।'}),
    'telegram': (('telegram', 'bot', 'টেলিগ্রাম'), 'Settings', {
        'en': 'Go to Settings → Telegram → Connect Telegram, then press Start in the bot chat. You can then ask about your books and get bill reminders there.',
        'bl': 'Settings → Telegram → Connect Telegram chepe bot chat-e Start chapun. Tarpor oikhanei hisab jiggesh korte parben ar bill-er reminder paben.',
        'bn': 'Settings → Telegram → Connect Telegram চেপে বট চ্যাটে Start চাপুন। তারপর সেখানেই হিসাব জিজ্ঞেস করতে পারবেন আর বিলের রিমাইন্ডার পাবেন।'}),
    'sms': (('sms', 'bkash', 'nagad', 'rocket', 'forward', 'forwarding', 'বিকাশ'), 'Settings', {
        'en': 'Settings → Payment SMS → Set up SMS forwarding gives a private link. Add it to a free SMS forwarder app on your Android phone; each payment SMS becomes a draft you save or skip.',
        'bl': 'Settings → Payment SMS → Set up SMS forwarding ekta gopon link dey. Android phone-er free SMS forwarder app-e link-ta din; proti payment SMS ekta draft hoy, apni Save ba Skip korben.',
        'bn': 'Settings → Payment SMS → Set up SMS forwarding একটি গোপন লিংক দেয়। অ্যান্ড্রয়েড ফোনের ফ্রি SMS ফরোয়ার্ডার অ্যাপে লিংকটি দিন; প্রতিটি পেমেন্ট SMS একটি ড্রাফট হয়, আপনি Save বা Skip করবেন।'}),
    'pdf': (('pdf', 'report', 'print', 'download', 'রিপোর্ট'), None, {
        'en': 'Press the download icon at the top of any page to get a PDF report with your balance, bills, cash activity and payment decisions.',
        'bl': 'Je kono page-er upore download icon chapun; balance, bill, cash activity ar payment shiddhanto shoho PDF report pabein.',
        'bn': 'যেকোনো পেজের উপরে ডাউনলোড আইকন চাপুন; ব্যালেন্স, বিল, নগদ লেনদেন আর পেমেন্টের সিদ্ধান্তসহ PDF রিপোর্ট পাবেন।'}),
    'theme': (('dark', 'light', 'theme', 'mode', 'অন্ধকার', 'ডার্ক'), None, {
        'en': 'Use the Dark / Light button at the top of the page to switch the theme.',
        'bl': 'Page-er upore Dark / Light button chepe theme bodlan.',
        'bn': 'পেজের উপরে Dark / Light বোতাম চেপে থিম বদলান।'}),
    'language': (('language', 'bhasha', 'bangla', 'english', 'ভাষা'), 'Settings', {
        'en': 'Choose a language from the menu in the side bar or in Settings → Language. Capzoryx supports 37 languages; your records stay as you typed them.',
        'bl': 'Side bar-er menu ba Settings → Language theke bhasha bachun. 37-ta bhasha ache; apnar entry jemon likhechen temni thakbe.',
        'bn': 'সাইডবারের মেনু বা Settings → Language থেকে ভাষা বাছুন। ৩৭টি ভাষা আছে; আপনার এন্ট্রি যেমন লিখেছেন তেমনই থাকবে।'}),
    'lender': (('bank', 'lender', 'share', 'credit', 'ব্যাংক', 'ব্যাংককে', 'ঋণদাতা'), 'Settings', {
        'en': 'Settings → Connections → Share with a lender. You choose what the bank sees and for how long; it gets totals and a band from A to D, never names. You send one link that opens the report. A signed cash-flow passport with a QR code is the other way.',
        'bl': 'Settings → Connections → Share with a lender. Bank ki dekhbe ar koto din, apni thik korben; tara mot hisab ar A theke D band dekhe, kono naam noy. Ekta link pathaben, sheta khullei report. QR code shoho cash-flow passport o dite paren.',
        'bn': 'Settings → Connections → Share with a lender। ব্যাংক কী দেখবে আর কত দিন, আপনি ঠিক করবেন; তারা মোট হিসাব আর A থেকে D ব্যান্ড দেখে, কোনো নাম নয়। একটি লিংক পাঠাবেন, খুললেই রিপোর্ট। QR কোডসহ ক্যাশ-ফ্লো পাসপোর্টও দিতে পারেন।'}),
    'limits': (('limit', 'limits', 'reserve', 'safe', 'shima', 'sima', 'nirapod', 'সীমা', 'রিজার্ভ', 'নিরাপদ'), 'Settings', {
        'en': 'Open Settings; "Your safe limits" is at the top. Write the cash you always want to keep in hand and the largest payment that may be approved, then press Save limits.',
        'bl': 'Settings khulun; upore "Your safe limits" ache. Shob shomoy hate koto taka rakhte chan ar shobcheye boro kon payment approve kora jabe ta likhe Save limits chapun.',
        'bn': 'সেটিংস খুলুন; উপরে "আপনার নিরাপদ সীমা" আছে। সব সময় হাতে কত টাকা রাখতে চান আর সবচেয়ে বড় কোন পেমেন্ট অনুমোদন করা যাবে তা লিখে "সীমা সেভ করুন" চাপুন।'}),
    'team': (('team', 'member', 'invite', 'share', 'sharing', 'staff', 'accountant', 'bookkeeper', 'manager', 'lok', 'karmochari', 'kormochari', 'সদস্য', 'শেয়ার'), 'Settings', {
        'en': 'Settings → Sharing → invite a person as approver, bookkeeper or viewer. Each role sees and does only what it should; you can remove access anytime.',
        'bl': 'Settings → Sharing theke kauke approver, bookkeeper ba viewer hishebe invite korun. Proti role shudhu nijer kaj korte pare; jokhon khushi access batil korte paren.',
        'bn': 'Settings → Sharing থেকে কাউকে approver, bookkeeper বা viewer হিসেবে আমন্ত্রণ জানান। প্রতিটি ভূমিকা শুধু নিজের কাজ করতে পারে; যখন খুশি প্রবেশাধিকার বাতিল করতে পারেন।'}),
    'offline': (('offline', 'internet', 'net', 'অফলাইন', 'ইন্টারনেট'), 'Data', {
        'en': 'Yes. Install Capzoryx, then entries made without internet are saved on the phone and sync automatically when you reconnect. Balances update after syncing.',
        'bl': 'Hya. Capzoryx install korle net chhara entry phone-e save thake, net firle nije sync hoy. Sync-er por balance update hoy.',
        'bn': 'হ্যাঁ। Capzoryx ইনস্টল করলে নেট ছাড়া এন্ট্রি ফোনে সেভ থাকে, নেট ফিরলে নিজে সিঙ্ক হয়। সিঙ্কের পর ব্যালেন্স আপডেট হয়।'}),
    'password': (('password', 'forgot', 'bhule', 'login', 'two', 'step', '2fa', 'পাসওয়ার্ড', 'ভুলে'), 'Settings', {
        'en': 'Change it in Settings → Password & 2-step, where you can also turn on two-step sign-in. If you forgot it, choose Forgot password on the sign-in page.',
        'bl': 'Settings → Password & 2-step theke bodlan, oikhane 2-step sign-in-o chalu korte paren. Bhule gele sign-in page-e Forgot password chapun.',
        'bn': 'Settings → Password & 2-step থেকে বদলান, সেখানে দুই-ধাপের সাইন-ইনও চালু করতে পারেন। ভুলে গেলে সাইন-ইন পেজে Forgot password চাপুন।'}),
    'quick_jump': (('ctrl', 'shortcut', 'search', 'khuji', 'jump', 'খুঁজব'), None, {
        'en': 'Press Ctrl+K (⌘+K on Mac) or the search icon, type a few letters of a page or action and press Enter.',
        'bl': 'Ctrl+K (Mac-e ⌘+K) ba search icon chapun, page-er naam-er kichu okkhor likhe Enter din.',
        'bn': 'Ctrl+K (ম্যাকে ⌘+K) বা সার্চ আইকন চাপুন, পেজের নামের কয়েকটি অক্ষর লিখে Enter দিন।'}),
    'backup': (('backup', 'export', 'clear', 'delete', 'reset', 'mucha', 'ব্যাকআপ', 'মুছ'), 'Settings', {
        'en': 'Settings → Data & workspaces lets you download a full backup and clear a workspace; a cleared workspace can be restored for a limited time.',
        'bl': 'Settings → Data & workspaces theke puro backup namate paren ar workspace clear korte paren; clear korle kichu shomoy porjonto ferot ana jay.',
        'bn': 'Settings → Data & workspaces থেকে পুরো ব্যাকআপ নামাতে পারেন আর ওয়ার্কস্পেস মুছতে পারেন; মুছলে কিছু সময় পর্যন্ত ফেরত আনা যায়।'}),
    'currency': (('currency', 'dollar', 'usd', 'mudra', 'মুদ্রা', 'ডলার'), None, {
        'en': 'Pick any currency in "Show amounts in" at the bottom of Today; amounts are converted at today\'s rate for display while your books stay in their own currency.',
        'bl': 'Today page-er niche "Show amounts in" theke je kono mudra bachun; ajker rate-e dekhabe, kintu hisab nijer mudray-i thakbe.',
        'bn': 'Today পেজের নিচে "Show amounts in" থেকে যেকোনো মুদ্রা বাছুন; আজকের রেটে দেখাবে, কিন্তু হিসাব নিজের মুদ্রাতেই থাকবে।'}),
}
PAGE_LABEL = {'Data': 'Add records', 'Invoices': 'Bills to pay', 'Cash flow': 'Look ahead', 'Financing': 'Loans', 'Approvals': 'Approvals',
              'Payroll': 'Salaries', 'Audit': 'Activity', 'Settings': 'Settings', 'Customers': 'Customers', 'Research': 'Research', 'Passport': 'Passport',
              'Counter': 'Shop counter', 'Goals': 'Goal boxes', 'Stock': 'Stock', 'Story': 'Your month', 'Business': 'Business setup'}

WHERE = {'kothay', 'kothai', 'kothaye'}  # "where", not "kotha" (speech)
ADVICE = re.compile(r'\b(?:bara\w*|kom[ai]\w*|kinbo|tulbo|uchit|should|worth|reduc\w*|lower|cut|negotiat\w*|credit|somoy|shomoy|more time|extra time)\b|বাড়া|কমা|কিনব|তুলব|উচিত|সময় চা|সময় চা|বাকিতে', re.I)

NET_TERM = re.compile(r'\bnet[ -]?(?:\d+|profit|income|margin|sales?|worth|cash|amount)\b', re.I)
EXPLAIN = re.compile(r'\b(?:difference|parthokko|tax|vat)\b|পার্থক্য|ভ্যাট|ট্যাক্স', re.I)
LOAN_PAPERS = re.compile(r'\b(?:papers?|documents?|kagoj\w*|collateral|guarantor)\b|কাগজ|জামানত|গ্যারান্টর', re.I)
NOT_LIMIT = re.compile(r'নিরাপদে রাখ|\b(?:nirapode|safely) (?:rakh\w*|keep|store)\b|\b(?:keep|store)\b.{0,20}\bsafe(?:ly)?\b|\b(?:data|information|privacy|private|tottho|buy|kinte|kinbo)\b|তথ্য|ডেটা|ডাটা|কিনতে|কিনব', re.I)


def match(normalized, tokens, text):
    """The guide entry a how-to question is about, or None."""
    best, score = None, 0
    for key in sorted(GUIDE, key=lambda k: k in GENERIC):
        hits = sum(1 for k in GUIDE[key][0] if k in tokens or (len(k) > 4 and any(t.startswith(k) and t not in WHERE for t in tokens)))
        if hits > score:
            best, score = key, hits
    # A how-to cue and one feature word, or two feature words on their own ("khata er page er chobi").
    if best in ('stock', 'add_record', 'invoices', 'sms', 'counter', 'collection', 'customers') and ADVICE.search(text):  # "eid er age ki stock barabo?" asks for advice, not for the page
        return None
    if best == 'offline' and NET_TERM.search(text) or best in ('loans', 'lender', 'invoices', 'stock') and EXPLAIN.search(text):
        return None
    if best == 'limits' and NOT_LIMIT.search(text):  # "is my data safe?" and "is it safe to buy a machine?" are other questions
        return None
    if best == 'loans' and LOAN_PAPERS.search(text):  # the guide article lists the papers; the Loans page does not
        return None
    return best if score >= 2 or (score and HOWTO.search(text)) else None
