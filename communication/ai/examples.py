"""Module 5 - Communication · Sprint 3 · story 5.5  ·  Owner: Ahmed Ridha Lazhari

Our own examples for the insult filter. The public data the filter also learns from is made of
comments about politics and videos; these sentences teach it how people write on CoRide, and the
Tunisian dialect in Latin letters ("3arbi": 3 = ع, 7 = ح, 9 = ق), which no public data covers.

To correct the filter, add a sentence to the right list and run:
    python manage.py train_insult_filter
"""

POLITE = """
Bonjour, je suis devant la gare
Je serai en retard de 10 minutes, désolé
Merci pour le trajet, conduite très agréable
Où est le point de rendez-vous ?
Est-ce que je peux prendre une valise ?
La voiture est une Clio rouge
La voiture noire est devant la pharmacie
La voiture était un peu sale mais le chauffeur est gentil
Le chauffeur est arrivé en retard et n'a pas prévenu
Trajet annulé au dernier moment, je suis déçu
Je ne recommande pas, il conduit trop vite
Mauvaise expérience, la climatisation ne marchait pas
Conduite dangereuse, il téléphonait au volant
Le prix est trop cher pour cette distance
Vous pouvez me déposer près de l'hôpital ?
J'ai un petit chien, est-ce que ça pose problème ?
Mon chat voyage dans sa cage
Je suis malade, je dois annuler ma place
Il y a un embouteillage, je suis bloqué
C'est fou, il pleut depuis ce matin
Quel temps de chien aujourd'hui, prenez un parapluie
Je suis bête, j'ai oublié mon sac dans votre voiture
Pardon, je me suis trompé d'adresse
Je suis une femme seule, est-ce qu'il y a d'autres passagères ?
Je suis tunisien et j'habite à Paris
Je suis noir, avec une veste verte, vous me verrez facilement
Je suis algérien, je découvre la Tunisie
Mon ami est juif et mange casher, on peut s'arrêter ?
On peut s'arrêter pour la prière ?
Je suis en fauteuil roulant, le coffre est assez grand ?
Ma mère est âgée, elle montera devant
Ne m'attendez pas, je prends le train
Je n'ai pas reçu de réponse, vous êtes toujours disponible ?
Ce n'est pas correct de partir sans attendre
Je ne suis pas content du service
Il m'a laissé attendre une heure sous le soleil
Ça tue, super playlist pendant le trajet
Je suis mort de fatigue, je vais dormir pendant la route
La route est pourrie après Béja, soyez prudent
Le pneu a crevé, je cherche une solution
Rendez-vous au café Le Chien qui fume
Combien de places il reste ?
D'accord, à demain 7h30
Mon numéro est dans mon profil
Parfait, je vous attends
Je porte un pull bleu
Pas de problème, prenez votre temps
C'était nul, je n'ai pas aimé ce trajet
Le conducteur fume dans la voiture, c'est désagréable
Musique trop forte et arrêt trop long
Hello, I am at the bus station
I will be ten minutes late, sorry
Thank you for the ride, very safe driver
Where is the meeting point?
Can I bring a big suitcase?
The car is a black Golf
The car was dirty and it smelled of smoke
The driver was late and did not answer
He cancelled one hour before, very disappointing
I do not recommend this driver, he drives too fast
Terrible trip, the air conditioning was broken
Dangerous driving, please be careful
The price is too high for this distance
Can you drop me near the hospital?
I have a small dog with me, is that a problem?
I am sick today, I have to cancel
There is a lot of traffic, I am stuck
It is crazy hot today, bring water
I was stupid, I forgot my bag in your car
Silly me, I gave you the wrong address
I am a woman travelling alone
I am black and I wear a green jacket
I am Jewish, can we stop to buy kosher food?
I am Muslim, can we stop for the prayer?
My friend is gay and lives in Sousse
I am disabled, is there space for a wheelchair?
My mother is old, she will sit in front
I am dead tired, I will sleep on the way
Killer playlist, thanks for the ride
How many seats are left?
Okay, see you tomorrow at 7:30
No problem, take your time
It was a bad experience
Worst trip of the year, two hours late
The music was too loud
You did not wait for me, that is not fair
I am not happy with this trip
Aslema, ena 9oddem el gare
Win el rendez-vous?
9addech el blasa?
Barcha merci 3al triq
Najem njib valise kbira?
Bech nit2akher 10 d9aye9, sama7ni
Sama7ni, dawart el 3onwen
El karhba kahla walla bidha?
Karhba n9iya w chauffeur behi
El karhba kenet msa5a chwaya
El chauffeur ja m5ar barcha
Ysou9 bel z9erba, rod belek
Ma 3jebnich el trajet
El thaman ghali barcha
3andi kalb sghir, mochkla?
Najem njib kalbi m3aya?
Najem njib 9attousa m3aya fel karhba?
Chrit tmar men Tozeur, njiblek chwaya
Nesta33rfou b ba3dhna 9oddem el 9ahwa
Ena mridh lyoum, lezem nannulli
Famma embouteillage kbir fi tri9 el marsa
Ti chbik ma tjewebch?
Yezzi, ija taw
Behi, nestanak ghodwa m3a 7 w noss
Tnajem tousselni 7dha sbitar?
9albi yowja3ni, nemchi lel tbib
Omi kbira, to93od 9oddem
Nheb nemchi l Sousse nhar el 7ad
Ma tensech tjib el flous
Rabbi m3ak, tri9 essalema
Ya3tik essa7a khouya
Labes 3lik? chnouma a7welek
Rak ta3bt barcha, rte7 chwaya
Inti win tawa? ena wsolt
Ma famma hatta mochkla
Chnowa ya sa7bi, jey walla la
Hani jey, dqi9tin
عسلامة، أنا قدام المحطة
وين نتقابلو غدوة؟
قداش البلاصة؟
برشا مرسي على الطريق
نجم نجيب فاليزة كبيرة معايا؟
سامحني باش نتأخر عشرة دقايق
الكرهبة كحلة ولا بيضا؟
الكرهبة كانت موسخة شوية
الشيفور جا متأخر برشا
يسوق بالزربة، رد بالك
ما عجبنيش الترجي
السوم غالي برشا
عندي كلب صغير، فمة مشكلة؟
نجم نجيب القطوسة معايا؟
أنا مريض اليوم، لازم نلغي
فمة زحمة كبيرة في طريق المرسى
علاش ما تجاوبش؟
باهي، نستناك غدوة مع السبعة
تنجم توصلني بحذا السبيطار؟
أمي كبيرة في العمر، تقعد قدام
أنا يهودي ونحب ناكل كاشير
نحب نوقفو باش نصليو
قلبي يوجع فيا، ماشي للطبيب
ربي معاك، طريق السلامة
يعطيك الصحة خويا
شكرا على الرحلة، السائق محترم
أين نقطة اللقاء؟
سأتأخر قليلا، آسف
السيارة سوداء أمام الصيدلية
الرحلة كانت سيئة والسائق تأخر ساعة
لا أنصح بهذا السائق
Chnowa a7welek khouya
Winek? rani nestana fik
Hani fel tri9, 5 d9aye9 w nousel
Taw nkallmek ki nousel
Mrigel, nchoufek ghodwa
Ey behi, ma famma hatta mochkel
Le, ma najjamch nji ghodwa
Wa9tech tkharrjou men Sfax?
Kifech najem nkhallas?
3tini noumrouk brabbi
Brabbi estanani dqi9a
Nheb n7ot sac kbir fel coffre
Mazel famma blayes?
Ana rkebt m3ak el jem3a li fetet
El triq m9asra, rod belek
Ta3mel mzeya wa9ef 9oddem el pharmacie
Nrawa7 l dar ba3d el khedma
Omek labes 3liha?
Sallem 3la bouk w ommek
Weldi sghir, 3andou 5 snin
Benti bech terkeb m3aya
Khouya bech yestanani fel gare
Wled 3ammi yeskno fi Nabeul
Bent khalti tousel m3aya
El klim ma yekhdemch, skhana barcha
El karhba msakra, win el mefta7?
Sakker el beb brabbi
Sakkarna el tri9 ma3adch najmou net3addew
Barra l tri9 el Marsa w dour 3al ymin
Barra chwaya l 9oddem, taw tchoufni
Yezzik men el z9erba, sou9 b chwaya
Yezzi 3ad, sayyarna wsolna
Ya khouya win wsolt?
Ya si Mohamed, hani 9oddem el dar
Ya madame, el blasa mte3ek 9oddem
Ya weldi rod belek 3la rou7ek
Ma ja 7ad, ena wa7di
Moch behi elli 3maltou, stannitek se3a
Rani metghachech 5ater ma jawebtnich
Ma3adch nerkeb m3ah, y3attel barcha
Trajet khayeb, ma n3awdouch
Chauffeur ma7lah w ysou9 b la39al
Service mti3kom t7foun
Hedhi 3asfour fel karhba
Asbat dar 3andi, nji ghodwa
Zebda w khobz lel tri9
Nekel haja w nji
El 7oma mte3na b3ida chwaya
Hmama fel marsa, nemchi n3oum
7ammem men el sbe7
Hamma fi Gabes, tetwa99af ghadi?
Kelma wa7da w nji
9a3da m3a s7abi fel 9ahwa
9adech men se3a?
El mahboula hedhi mta3 el météo, mtar w chems
Ntouma 9addech?
Ahna thletha w m3ana kalb
Nkallmek fel lil
الأم متاعك لاباس عليها؟
سلم على بوك وأمك
ولدي صغير، عمره خمسة سنين
بنتي باش تركب معايا
سكر الباب بربي
الطريق مسكرة، ما عادش نجمو نتعداو
برا لقدام شوية، تو تشوفني
يا خويا وين وصلت؟
مش باهي اللي عملتو، استنيتك ساعة
راني متغشش خاطر ما جاوبتنيش
ما عادش نركب معاه، يعطل برشا
السائق محترم ويسوق بالعقل
المطر قوي اليوم، سوق بشوية
كلمني كي توصل
باهي، نشوفك غدوة
معانا كلب صغير، ما يقلقش
نحبو نمشيو لحديقة الحيوان مع الصغار
الحمام في المرسى
السيارة نظيفة والرحلة ممتازة
On va au zoo voir les singes, il reste deux places ?
Il y a un porc entier dans le camion devant nous
Je transporte une vache en peluche pour ma fille
Ma valise est grosse, vous avez de la place ?
Ce passager était en retard, mais poli
La conductrice est prudente et ponctuelle
Je vais mourir de rire, bonne ambiance
Tu m'as laissé sur la route, pourquoi ?
Réponds-moi s'il te plaît
Je connais bien la route
On se retrouve à la concession Renault
Tu conduis bien, merci
Je me casse à midi, il faut partir avant
Voleurs signalés à la gare, gardez vos sacs près de vous
On m'a volé mon sac à la gare
We are going to the zoo to see the monkeys
The driver left me on the road without a word
He never answered me and I paid twice
You drive very well, thank you
Please answer me when you can
Shut the door gently please
I hit a dog on the road, I am late
My bag was stolen at the station
We listened to a fool's love song
I assume the class starts at eight
""".strip().splitlines()

INSULTS = """
T'es qu'un idiot
Espèce d'imbécile
Pauvre con
Gros connard
Quelle connasse
Va te faire foutre
Va te faire enculer
Fils de pute
Ferme ta gueule
Ta gueule
Sale chien
Sale arabe
Sale noir, rentre chez toi
Sale juif
Tu es un gros débile
Bande d'abrutis
Espèce de crétin, tu sais pas conduire
Tu conduis comme une merde
Tu n'es qu'une merde
Salope
Sale pute
Petit merdeux
Enfoiré, tu m'as laissé sur la route
Bouffon, réponds-moi
T'es une ordure
Raclure
Sale voleur, sale rat
Nique ta mère
Ntm
Je t'emmerde
Casse-toi pauvre type
Je vais te casser la gueule
Je vais te tuer
Crève
Le chauffeur est un connard
La conductrice est une grosse vache
Ce passager est un porc et un attardé
Chauffeur débile et malpoli, un vrai abruti
Tarlouze
Pédé
You are an idiot
You stupid moron
What an asshole
Fuck you
Fuck off
Go to hell, bastard
Son of a bitch
You bitch
Shut up, you fool
Shut the fuck up
You are trash
You piece of shit
Dumbass
Dickhead
Dirty pig
You drive like a retard
Filthy arab
Dirty jew
Go back to your country, monkey
I will kill you
I will break your face
The driver is a complete moron
This passenger is a pathetic loser
Stupid whore
Ugly fat cow
You are so dumb
Scumbag, you left me there
Ya kalb
Ya kalb ya ibn el kalb
Inti kalb
Ya 7mar
Ya hmar
Inti hmar kbir
7mar w ma yfhem chay
Ya bhim
Bhim, ma ta3rafch tsou9
Ya bhima
Ya 7ayawen
Ya hayawen
Ya 7allouf
Ya hallouf
Ya zebla
Inti zebla
Ya khamej
Ya khmaj
Ya wse5
Ya wsekh
Ya msa5
Ya sare9 ya kalb
Ya t7an
Ya ta7an
Ya tahan
Ya miboun
Miboun
Ya 9a7ba
9a7ba
Ya kahba
Wled 9a7ba
Weld el 9a7ba
Wlad el kahba
Bent el 9a7ba
Nik ommek
Nik omek
Nnik ommek
Barra nik
Barra nayek
Barra nayyek
Yezzi men el 9a7b
3asba
3asba lik
Asba
Aasba 3lik
Zebbi
Zebi
Fi zebbi
Ya zebbi
Ya mahboul
Ya mahboul ya bhim
Ya msattek
Ya jeyef
Ya jayef
Ya 3attay
Ya attay
Ya mnayek
Mnayka
Ya manyek
Ya nayek
Sakker fommek ya kalb
Sakker jlaltek
Yel3an waldik
Yn3an waldik
Yn3al bouk
Yel3en bouk
Allah yel3nek
Naadin ommek
Na3din ommek
Taw nkasserlek wejhek
Taw no9tlek
El chauffeur kalb w sare9
El chauffeur hmar
Chauffeur bhim w miboun
يا كلب
يا كلب يا ابن الكلب
انت كلب
يا حمار
انت حمار
حمار ما يفهم شي
يا بهيم
بهيم ما تعرفش تسوق
يا بهيمة
يا حيوان
يا حلوف
يا خنزير
يا زبلة
يا خامج
يا موسخ
يا سارق يا كلب
يا طحان
يا ميبون
ميبون
يا قحبة
قحبة
ولد القحبة
ولاد القحبة
بنت القحبة
نيك أمك
برا نيك
برا نايك
يا منيك
عصبة
عصبة ليك
زبي
في زبي
يا مهبول
يا جايف
يا عطاي
سكر فمك يا كلب
سكر جلالتك
يلعن والديك
ينعن والديك
ينعل بوك
الله يلعنك
نعن دين أمك
تو نكسرلك وجهك
توا نقتلك
الشيفور كلب وسارق
الشيفور حمار
يا غبي
أنت غبي
يا أحمق
يا حقير
يا كلب يا حقير
يا ابن العاهرة
يا عاهرة
اخرس يا تافه
سأقتلك
السائق حيوان وغبي
يا كحلوش
Chbik ya bhim ma tjewebch
Winek ya kalb rani nestana
Rak 7mar w barra
Mok kahba
Omek 9a7ba
Ommek el 9a7ba
Bouk kalb
Nayek
Nyek
Ya wlad el kelb
Ya weld el kelb
Kleb
Klab lkoll
9oua7eb
Ya zamel
Zamel
Ya zemla
Tfouh 3lik
Tfou 3lik ya khamej
Rabbi yel3nek
Ya felsa
Ya jahel ya bhim
Ya ghabi
Inti ghbi barcha
Ya 7a9ir
Ya sefel
Ya safel
Zok ommek
Zokk omek
Terma
Zebbour ommek
Sormek
Ya krahet
Msakker mokhek ya 7mar
يا زامل
زامل
يا ولد الكلب
يا ولاد الكلب
كلاب الكل
أمك قحبة
بوك كلب
تفوه عليك
يا سافل
يا جاهل يا بهيم
زك أمك
قحاب
وينك يا كلب راني نستنى
علاش ما تجاوبش يا حمار
Connards de chauffeurs
Tu es stupide ou quoi
Vous êtes vraiment stupide
Espèce de con
Gros porc
Grosse vache
Vieux con
T'es con ou quoi
Quel gros con ce chauffeur
Tu pues, sale clochard
Dégage, minable
Sale handicapé
Clochard
Sale gouine
Sous-merde
Trou du cul
Fdp
Tg
Batard
Fuck your mother
Motherfucker
Stupid driver, learn to drive you idiot
Damn cunt
Prick
You are a disgusting animal
Loser
Faggot
Nigger
Dirty black
""".strip().splitlines()
