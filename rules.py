"""Página de normas en español, catalán e inglés. Los números salen de los valores reales del juego."""
from __future__ import annotations

import html as _html
import re
from pathlib import Path

import plaza
import pets
import residents

HEAD = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>body{{font-family:system-ui,sans-serif;background:#f4f1ea;color:#1f2a24;margin:0;padding:12px}}
main{{max-width:560px;margin:0 auto;background:#fff;border-radius:14px;padding:16px}}h1{{font-size:1.3rem}}h2{{font-size:1.05rem;margin-top:18px}}a{{color:#2e7d5b}}
.lang{{float:right;font-size:.9rem}}.lang a{{margin-left:8px}}</style></head><body><main>
<div class="lang">{langs}</div><a href="/">{back}</a><h1>{h1}</h1>
"""

TEXT = {
    "es": {
        "title": "Normas · Mascotas", "back": "← Volver al juego", "h1": "📜 Normas del juego",
        "species": {"cat": "Gato", "dog": "Perro", "rabbit": "Conejo"}, "needs": {"food": "comer", "water": "beber", "clean": "limpiar", "move": "mover"},
        "body": """<p>El dueño puede equivocarse, pasarse o descuidar, y la mascota sufre las consecuencias. Te avisamos de lo importante (tienes el buzón 🔔), pero el juego no decide por ti.</p>
<h2>Adoptar</h2><ul><li>Eliges especie, sexo, edad y nombre. Una cría tarda {adult_days} días en ser adulta.</li>
<li>Mientras tengas una mascota que no sea adulta, no puedes adoptar otra. Máximo 3 mascotas.</li><li>Para adoptar otra, tus mascotas deben tener la licencia.</li></ul>
<h2>Necesidades (cada día)</h2><ul>{targets}</ul><p>El día cambia a las <b>00:00 (hora de Madrid)</b>, sin importar a qué hora hayas atendido a tu mascota ayer. Entre un cuidado y el siguiente, la mascota necesita una pausa de {action_pause_seconds} segundos (comiendo, bebiendo, limpiando…). Comer, beber y limpiar gastan una ración de tu <b>despensa</b>, también cuando te pasas.</p>
<h2>🛒 Súper y despensa</h2><ul><li>Se compra en el Súper con un carrito: eliges, pagas y lo comprado pasa a la despensa. Eliges cuántas raciones llevas (para 1, 2… 7 días o más) y pagas por ración: pienso {price_food} ratos, higiene {price_clean}, agua {price_water}.</li>
<li>El agua es gratis, pero hay que ir a cargarla.</li><li>Si te quedas sin comida o limpieza, hay una <b>ración de emergencia</b> por {emergency_price} ratos.</li>
<li>⚠️ El súper también vende cosas para personas (🧑) y limpieza del hogar (🏠). No son aptas para animales: si se las das, la mascota enferma (intoxicación).</li><li>También hay accesorios (collar, jaula, sombrero, abrigo): se compran aquí y se ponen en 🏘️ Lugares → 🎀 Accesorios.</li></ul>
<p>🏃 Por el tiempo dedicado a pasear a tu mascota ganas <b>{reward_move} rato</b>, como máximo una vez al día por mascota. Si te pasas paseando, se te restan <b>{penalty_move}</b>.</p>
<h2>Si te pasas</h2><p>Pulsar una necesidad ya cubierta es un exceso. Se cuentan los excesos de hoy:</p>
<ol><li>«¡Ya estoy llena!», sin consecuencias.</li><li>Enferma (empacho, irritación o sobreesfuerzo). El tratamiento cuesta {treat_cost} ratos.</li><li>Va a la clínica.</li></ol>
<h2>Si descuidas</h2><ul><li>Más de {late} horas sin atender una necesidad: punto naranja. Más de {very_late}: rojo.</li>
<li>{neglect_ill} horas: enferma por descuido (el tratamiento le da un nuevo comienzo).</li><li>{neglect_clinic} horas: va a la clínica.</li></ul>
<h2>💗 Cariño</h2><ul><li>Cada mascota tiene un cariño de 0 a 100. Baja unos {affection_decay} puntos al día ({affection_decay_company} si vive con otra mascota que le hace compañía).</li>
<li>🤗 Las <b>caricias</b> son gratis y dan {affection_pet} puntos. 🎾 El <b>juego de la pelota</b> se juega con una pelota del Súper (pasillo 🧸 Juguetes) que da {ball_games} partidas: lanzas {ball_throws} veces y, por cada una que la mascota recoge, ganas {affection_catch} puntos.</li>
<li>Si ya está al máximo, se queja («¡Ya estoy llena de mimos!») y no pasa nada más.</li>
<li>Con cariño a cero está <b>triste</b>: no da el rato del paseo.</li></ul>
<h2>🏛️ Plaza y amistades</h2><ul><li>En la Plaza aparecen las mascotas de otros jugadores que tienen <b>xip</b>, con el alias de su dueño. Sin xip, una mascota no hace vida social.</li>
<li>🏘️ El <b>Vecindario</b> son mascotas fijas que siempre están en la Plaza: aceptan tu amistad al momento (hasta {residents_max} amistades contigo cada una), pero no juegan ni quedan.</li>
<li>La amistad es entre mascotas: pides amistad a una y su dueño acepta o rechaza. Las peticiones caducan a los {invitation_hours} horas.</li><li>📣 <b>Vida social y medallas:</b> la Plaza enseña en «Vida social» los logros recientes de las mascotas con xip (aprender una orden, el diploma, cariño 100, victorias de ping-pong, accesorios, amistades y días en casa) durante 60 días. Cada tarjeta lleva las 3 medallas más nuevas de esa mascota.</li><li>💬 <b>Mensajes entre amigas:</b> en la ficha de una amiga puedes escribirle eligiendo una frase de una lista (saludos, ánimos, invitaciones a jugar). Solo entre amigas con xip. Máximo {chat_daily} mensajes al día a cada amiga y {chat_unanswered} seguidos sin respuesta: cuando te contesta (o pasan {chat_window_days} días) vuelves a poder escribirle. Los mensajes se borran a los {chat_keep_days} días.</li></ul>
<h2>☕ Quedadas entre amigas</h2><ul><li>Las mascotas amigas pueden quedar si las dos tienen xip y la vacuna de su etapa y no están enfermas ni en la clínica. Cada mascota, una quedada de cada tipo al día.</li>
<li><b>Virtual</b>, cuando quieras: cada mascota gana {meet_virtual_affection} de cariño y quien la propone, {meet_virtual_ratos} rato.</li>
<li><b>En línea</b>, si el dueño de la amiga está jugando ahora: le llega la invitación y tiene 5 minutos para aceptar. Cada mascota gana {meet_online_affection} de cariño y cada jugador, {meet_online_ratos} ratos.</li></ul>
<h2>Accesorios</h2><ul>
<li>Cada mascota puede llevar hasta 2 accesorios a la vez, y solo los de su especie: collar (gatos y perros), jaula (conejos), abrigo (perros) y sombrero (todas).</li>
<li>Con un accesorio puesto, el cariño baja más despacio: {acc_decay_own} puntos menos al día con collar, jaula o abrigo, y {acc_decay_hat} con el sombrero.</li>
<li>Se ven junto a su nombre, también en la Plaza. Al quitarlo vuelve a tu despensa.</li></ul>
<h2>Ping-pong</h2><ul>
<li>Entre dos mascotas amigas, con los dos dueños en línea. Uno invita y el otro tiene 5 minutos para aceptar.</li>
<li>Se juega en dos tiempos de {pong_points} puntos: en el primero saca una mascota y en el segundo, la otra. Gana la partida quien gana más tiempos; si cada uno gana uno, es empate.</li>
<li>Las primeras {pong_free_games} partidas del día de cada pareja (los empates no cuentan): cada mascota gana {pong_affection} de cariño y cada jugador, {pong_ratos} ratos. Quien gana la partida, {pong_win_affection} de cariño y {pong_win_ratos} ratos más.</li>
<li>Se puede seguir jugando todo lo que se quiera, y el que pierde puede pedir la revancha, pero a partir de ahí solo se premia cada tiempo ganado: {pong_round_affection} de cariño y {pong_round_ratos} ratos.</li>
<li>Si alguien deja la partida más de 10 segundos, pierde y quien se queda cobra el premio base.</li></ul>
<h2>🏥 Xip, vacuna y licencia (botón «Clínica» de cada mascota)</h2><ul>
<li>Se compran en el <b>Súper, pasillo 💊 Farmacia</b>, y se aplican desde el botón «Clínica» de la mascota.</li>
<li><b>Xip</b> ({price_chip} ratos, una vez en la vida): con xip, la mascota nunca se pierde del todo en la protectora; sin xip, se pierde a los {shelter_lost_days} días.</li>
<li><b>Vacuna</b> ({price_vaccine} ratos): vale para la etapa de vida actual (cría, joven, adulto). Al cambiar de etapa hay que vacunar otra vez.</li>
<li><b>Licencia</b> ({price_license} ratos, una vez en la vida): exige xip y vacuna en vigor. Sin licencia en tus mascotas, no puedes adoptar más.</li></ul>
<h2>🦠 Virus y epidemias</h2><p>Cada {outbreak_min_days} a {outbreak_max_days} días llega un brote al juego. Un <b>virus</b> contagia a la mitad de las mascotas sin vacuna; una <b>epidemia</b>, a todas. Las vacunadas son inmunes. Una mascota enferma de virus o epidemia que pasa {outbreak_clinic_hours} horas sin tratamiento ingresa en la clínica.</p>
<h2>Clínica</h2><p>No sale sola: hay que pagar <b>{clinic_base} ratos + {clinic_per_day} por cada día entero</b> dentro. A los {clinic_to_shelter_days} días pasa a la protectora.</p>
<h2>Protectora</h2><p>Se recupera pagando <b>{shelter_base} ratos + {shelter_per_day} por cada día entero</b>. A los {shelter_lost_days} días se pierde para siempre.</p><p>Aparte, en 🏘️ Lugares → 🏠 Protectora esperan casa las mascotas cuyo cuidador se fue del juego: se cuidan solas hasta que alguien las adopta (gratis, con las mismas reglas de adopción).</p>
<h2>🏘️ Lugares</h2><p>Clínica, Súper, Despensa, Accesorios, Peluquería, Escuela, Vacaciones y Protectora.</p><h2>🎓 Escuela</h2><p>En 🏘️ Lugares → 🎓 Escuela, una mascota sana, en casa y contenta puede ir a clase una vez al día. La clase se compra antes en el 🛒 Súper (🎟️ Servicios) por <b>{school_cost} ratos</b>. Hay cuatro órdenes (Sentarse, Dar la pata, Quieto y Ven) y cada una se aprende tras <b>{school_passes} clases</b> superadas. Sentarse y Dar la pata se practican con el juego «Imita el gesto»: miras una secuencia de gestos y la repites (se permite 1 fallo). Quieto y Ven, con «Premio a tiempo»: un marcador va de lado a lado y pulsas «Premio» cuando está en la zona verde; hay 3 intentos y con 2 aciertos la clase está superada (la zona verde se estrecha un poco a medida que aprende). Nunca hay castigo: si no sale, se prueba otro día, y cada clase da <b>{school_affection}</b> puntos de cariño. Con las cuatro órdenes llega el diploma 🎓, que se ve en su nombre y en la Plaza y le frena <b>{school_slow}</b> punto de cariño al día.</p><h2>✂️ Peluquería</h2><p>En 🏘️ Lugares → ✂️ Peluquería, una mascota sana y en casa puede darse un baño y corte. Se compra antes en el 🛒 Súper (🎟️ Servicios) por <b>{groom_cost} ratos</b> y se gasta desde la peluquería: su cariño sube <b>{groom_affection}</b> puntos y durante <b>{groom_effect_days} días</b> va «Arreglada» (✂️): el cariño le baja <b>{groom_slow}</b> puntos menos al día. Hay que esperar <b>{groom_cooldown_days} días</b> para volver.</p><h2>📧 Avisos por correo</h2><p>Si pasan más de dos días sin que nadie atienda a tu mascota, te mandamos un único correo antes de que enferme. Solo si tu correo está confirmado y no has entrado al juego en las últimas horas. Puedes desactivarlo en el menú ☰ → «Avisos por correo».</p><p>Si creas tu cuenta y no adoptas ninguna mascota, te escribimos como mucho dos veces (a las 24 horas y tres días después) para recordarte que una mascota espera casa.</p><h2>🏖️ Vacaciones</h2><p>Si vas a estar fuera, desde 🏘️ Lugares → 🏖️ Vacaciones puedes mandar a una mascota sana de vacaciones. Los días se compran antes en el 🛒 Súper (🎟️ Servicios) a <b>{pause_cost_day} ratos por día</b>; los que no uses se quedan en la despensa. El máximo de una pausa es de <b>{pause_max_days} días</b>. Mientras dura, no se deteriora ni enferma, pero tampoco gana cariño ni ratos y no sale de casa. Su edad y su vacuna siguen contando. Puedes volver antes cuando quieras. Después hay que esperar <b>{pause_cooldown_days} días</b> para pedir otra pausa.</p><h2>🎁 Código de amigo</h2><p>Cada jugador tiene un código personal (menú ☰). Si un amigo se apunta con tu enlace o con tu código y, ya con el correo confirmado, cuida de su mascota durante <b>{invite_days} días distintos</b>, los dos ganáis <b>{invite_reward} ratos</b>. Cada jugador puede cobrar como máximo <b>{invite_cap} premios</b>, y cada cuenta solo puede usar un código.</p><h2>🧒 Modo invitado</h2><p>Puedes jugar sin registrarte: eliges una mascota y empiezas. Como invitado cuidas a una sola mascota y usas el Súper básico, la despensa y el diario. La Plaza, las amistades, la Clínica, la Peluquería, la Escuela, las Vacaciones, los Accesorios y el código de amigo se desbloquean al crear tu cuenta, sin perder tu mascota. La sesión se guarda 30 días en tu navegador: si borras sus datos, o pasan <b>14 días sin entrar</b>, la cuenta de invitado y su mascota desaparecen.</p><h2>Tu cuenta</h2><p>Puedes borrar tu cuenta desde el menú ☰: escribes el nombre de una de tus mascotas y confirmas con un enlace que te llega al correo. Se borran tus datos y tus mascotas pasan a la protectora, donde otros jugadores pueden adoptarlas.</p><h2>Bienestar</h2><p>El juego mide cuánto tiempo lo tienes abierto, solo para cuidar de ti: si llevas mucho rato, te lo diremos con un aviso amable. Esa información solo la ve la administración y no cambia nada de tu mascota.</p><h2>Ratos</h2><p>Empiezas con {start_ratos}. Al adoptar tu primera mascota cobras una paga de {pay_weekly} ratos, y después otra cada 7 días. Puedes llegar a −{overdraft} ratos para lo esencial (tratamiento, clínica, protectora).</p>""",
    },
    "ca": {
        "title": "Normes · Mascotes", "back": "← Torna al joc", "h1": "📜 Normes del joc",
        "species": {"cat": "Gat", "dog": "Gos", "rabbit": "Conill"}, "needs": {"food": "menjar", "water": "beure", "clean": "netejar", "move": "moure"},
        "body": """<p>L'amo pot equivocar-se, passar-se o descuidar-se, i la mascota en pateix les conseqüències. T'avisem del que és important (tens la bústia 🔔), però el joc no decideix per tu.</p>
<h2>Adoptar</h2><ul><li>Tries espècie, sexe, edat i nom. Una cria triga {adult_days} dies a ser adulta.</li>
<li>Mentre tinguis una mascota que no sigui adulta, no en pots adoptar una altra. Màxim 3 mascotes.</li><li>Per adoptar-ne una altra, les teves mascotes han de tenir la llicència.</li></ul>
<h2>Necessitats (cada dia)</h2><ul>{targets}</ul><p>El dia canvia a les <b>00:00 (hora de Madrid)</b>, sense importar a quina hora hagis atès la teva mascota ahir. Entre una cura i la següent, la mascota necessita una pausa de {action_pause_seconds} segons (menjant, bevent, netejant…). Menjar, beure i netejar gasten una ració del teu <b>rebost</b>, també quan te'n passes.</p>
<h2>🛒 Súper i rebost</h2><ul><li>Es compra al Súper amb un carro: tries, pagues i el que has comprat passa al rebost. Tries quantes racions portes (per a 1, 2… 7 dies o més) i pagues per ració: pinso {price_food} estones, higiene {price_clean}, aigua {price_water}.</li>
<li>L'aigua és gratis, però cal anar a carregar-la.</li><li>Si et quedes sense menjar o neteja, hi ha una <b>ració d'emergència</b> per {emergency_price} estones.</li>
<li>⚠️ El súper també ven coses per a persones (🧑) i neteja de la llar (🏠). No són aptes per als animals: si els les dones, la mascota emmalalteix (intoxicació).</li><li>També hi ha accessoris (collaret, gàbia, barret, abric): es compren aquí i es posen a 🏘️ Llocs → 🎀 Accessoris.</li></ul>
<p>🏃 Pel temps dedicat a passejar la teva mascota guanyes <b>{reward_move} estona</b>, com a màxim un cop al dia per mascota. Si te'n passes passejant, se't resten <b>{penalty_move}</b>.</p>
<h2>Si te'n passes</h2><p>Prémer una necessitat ja coberta és un excés. Es compten els excessos d'avui:</p>
<ol><li>«Ja estic plena!», sense conseqüències.</li><li>Emmalalteix (indigestió, irritació o sobreesforç). El tractament costa {treat_cost} estones.</li><li>Va a la clínica.</li></ol>
<h2>Si descuides</h2><ul><li>Més de {late} hores sense atendre una necessitat: punt taronja. Més de {very_late}: vermell.</li>
<li>{neglect_ill} hores: emmalalteix per descuit (el tractament li dona un nou començament).</li><li>{neglect_clinic} hores: va a la clínica.</li></ul>
<h2>💗 Afecte</h2><ul><li>Cada mascota té un afecte de 0 a 100. Baixa uns {affection_decay} punts al dia ({affection_decay_company} si viu amb una altra mascota que li fa companyia).</li>
<li>🤗 Les <b>carícies</b> són gratis i donen {affection_pet} punts. 🎾 El <b>joc de la pilota</b> es juga amb una pilota del Súper (passadís 🧸 Joguines) que dona {ball_games} partides: llences {ball_throws} vegades i, per cada una que la mascota recull, guanyes {affection_catch} punts.</li>
<li>Si ja és al màxim, es queixa («Ja estic plena de carícies!») i no passa res més.</li>
<li>Amb l'afecte a zero està <b>trista</b>: no dona l'estona del passeig.</li></ul>
<h2>🏛️ Plaça i amistats</h2><ul><li>A la Plaça apareixen les mascotes d'altres jugadors que tenen <b>xip</b>, amb l'àlies del seu amo. Sense xip, una mascota no fa vida social.</li>
<li>🏘️ El <b>Veïnat</b> són mascotes fixes que sempre són a la Plaça: accepten la teva amistat a l'instant (fins a {residents_max} amistats amb tu cadascuna), però no juguen ni queden.</li>
<li>L'amistat és entre mascotes: demanes amistat a una i el seu amo accepta o rebutja. Les peticions caduquen a les {invitation_hours} hores.</li><li>📣 <b>Vida social i medalles:</b> la Plaça mostra a «Vida social» els assoliments recents de les mascotes amb xip (aprendre una ordre, el diploma, afecte 100, victòries de ping-pong, accessoris, amistats i dies a casa) durant 60 dies. Cada targeta porta les 3 medalles més noves d'aquella mascota.</li><li>💬 <b>Missatges entre amigues:</b> a la fitxa d'una amiga li pots escriure triant una frase d'una llista (salutacions, ànims, invitacions a jugar). Només entre amigues amb xip. Màxim {chat_daily} missatges al dia a cada amiga i {chat_unanswered} seguits sense resposta: quan et respon (o passen {chat_window_days} dies) tornes a poder escriure-li. Els missatges s'esborren als {chat_keep_days} dies.</li></ul>
<h2>☕ Quedades entre amigues</h2><ul><li>Les mascotes amigues poden quedar si totes dues tenen xip i la vacuna de la seva etapa i no estan malaltes ni a la clínica. Cada mascota, una quedada de cada tipus al dia.</li>
<li><b>Virtual</b>, quan vulguis: cada mascota guanya {meet_virtual_affection} d'afecte i qui la proposa, {meet_virtual_ratos} estona.</li>
<li><b>En línia</b>, si l'amo de l'amiga està jugant ara: li arriba la invitació i té 5 minuts per acceptar. Cada mascota guanya {meet_online_affection} d'afecte i cada jugador, {meet_online_ratos} estones.</li></ul>
<h2>Accessoris</h2><ul>
<li>Cada mascota pot portar fins a 2 accessoris alhora, i només els de la seva espècie: collaret (gats i gossos), gàbia (conills), abric (gossos) i barret (totes).</li>
<li>Amb un accessori posat, l'afecte baixa més a poc a poc: {acc_decay_own} punts menys al dia amb collaret, gàbia o abric, i {acc_decay_hat} amb el barret.</li>
<li>Es veuen al costat del seu nom, també a la Plaça. En treure'l torna al teu rebost.</li></ul>
<h2>Ping-pong</h2><ul>
<li>Entre dues mascotes amigues, amb els dos amos en línia. Un convida i l'altre té 5 minuts per acceptar.</li>
<li>Es juga en dues parts de {pong_points} punts: a la primera serveix una mascota i a la segona, l'altra. Guanya la partida qui guanya més parts; si cadascú en guanya una, és empat.</li>
<li>Les primeres {pong_free_games} partides del dia de cada parella (els empats no compten): cada mascota guanya {pong_affection} d'afecte i cada jugador, {pong_ratos} estones. Qui guanya la partida, {pong_win_affection} d'afecte i {pong_win_ratos} estones més.</li>
<li>Es pot continuar jugant tant com es vulgui, i qui perd pot demanar la revenja, però a partir d'aquí només es premia cada part guanyada: {pong_round_affection} d'afecte i {pong_round_ratos} estones.</li>
<li>Si algú deixa la partida més de 10 segons, perd i qui es queda cobra el premi base.</li></ul>
<h2>🏥 Xip, vacuna i llicència (botó «Clínica» de cada mascota)</h2><ul>
<li>Es compren al <b>Súper, passadís 💊 Farmàcia</b>, i s'apliquen des del botó «Clínica» de la mascota.</li>
<li><b>Xip</b> ({price_chip} estones, un cop a la vida): amb xip, la mascota mai no es perd del tot a la protectora; sense xip, es perd als {shelter_lost_days} dies.</li>
<li><b>Vacuna</b> ({price_vaccine} estones): val per a l'etapa de vida actual (cria, jove, adult). En canviar d'etapa cal vacunar una altra vegada.</li>
<li><b>Llicència</b> ({price_license} estones, un cop a la vida): exigeix xip i vacuna en vigor. Sense llicència a les teves mascotes, no en pots adoptar més.</li></ul>
<h2>🦠 Virus i epidèmies</h2><p>Cada {outbreak_min_days} a {outbreak_max_days} dies arriba un brot al joc. Un <b>virus</b> contagia la meitat de les mascotes sense vacuna; una <b>epidèmia</b>, totes. Les vacunades són immunes. Una mascota malalta de virus o epidèmia que passa {outbreak_clinic_hours} hores sense tractament ingressa a la clínica.</p>
<h2>Clínica</h2><p>No en surt sola: cal pagar <b>{clinic_base} estones + {clinic_per_day} per cada dia sencer</b> a dins. Als {clinic_to_shelter_days} dies passa a la protectora.</p>
<h2>Protectora</h2><p>Es recupera pagant <b>{shelter_base} estones + {shelter_per_day} per cada dia sencer</b>. Als {shelter_lost_days} dies es perd per sempre.</p><p>A banda, a 🏘️ Llocs → 🏠 Protectora esperen casa les mascotes el cuidador de les quals ha marxat del joc: es cuiden soles fins que algú les adopta (gratis, amb les mateixes regles d'adopció).</p>
<h2>🏘️ Llocs</h2><p>Clínica, Súper, Rebost, Accessoris, Perruqueria, Escola, Vacances i Protectora.</p><h2>🎓 Escola</h2><p>A 🏘️ Llocs → 🎓 Escola, una mascota sana, a casa i contenta pot anar a classe un cop al dia. La classe es compra abans al 🛒 Súper (🎟️ Serveis) per <b>{school_cost} estones</b>. Hi ha quatre ordres (Seure, Donar la pota, Quiet i Vine) i cadascuna s'aprèn després de <b>{school_passes} classes</b> superades. Seure i Donar la pota es practiquen amb el joc «Imita el gest»: mires una seqüència de gestos i la repeteixes (es permet 1 error). Quiet i Vine, amb «Premi a temps»: un marcador va d'una banda a l'altra i prems «Premi» quan és a la zona verda; hi ha 3 intents i amb 2 encerts la classe està superada (la zona verda s'estreta una mica a mesura que aprèn). Mai hi ha càstig: si no surt, es prova un altre dia, i cada classe dóna <b>{school_affection}</b> punts d'afecte. Amb les quatre ordres arriba el diploma 🎓, que es veu al seu nom i a la Plaça i li frena <b>{school_slow}</b> punt d'afecte al dia.</p><h2>✂️ Perruqueria</h2><p>A 🏘️ Llocs → ✂️ Perruqueria, una mascota sana i a casa pot fer-se un bany i tall. Es compra abans al 🛒 Súper (🎟️ Serveis) per <b>{groom_cost} estones</b> i es gasta des de la perruqueria: el seu afecte puja <b>{groom_affection}</b> punts i durant <b>{groom_effect_days} dies</b> va «Arreglada» (✂️): l'afecte li baixa <b>{groom_slow}</b> punts menys al dia. Cal esperar <b>{groom_cooldown_days} dies</b> per tornar-hi.</p><h2>📧 Avisos per correu</h2><p>Si passen més de dos dies sense que ningú atengui la teva mascota, t'enviem un únic correu abans que emmalalteixi. Només si el teu correu està confirmat i no has entrat al joc en les últimes hores. Pots desactivar-ho al menú ☰ → «Avisos per correu».</p><p>Si crees el teu compte i no adoptes cap mascota, t'escrivim com a molt dues vegades (a les 24 hores i tres dies després) per recordar-te que una mascota espera casa.</p><h2>🏖️ Vacances</h2><p>Si has de ser fora, des de 🏘️ Llocs → 🏖️ Vacances pots enviar una mascota sana de vacances. Els dies es compren abans al 🛒 Súper (🎟️ Serveis) a <b>{pause_cost_day} estones per dia</b>; els que no facis servir es queden al rebost. El màxim d'una pausa és de <b>{pause_max_days} dies</b>. Mentre dura, no es deteriora ni emmalalteix, però tampoc guanya afecte ni estones i no surt de casa. La seva edat i la seva vacuna continuen comptant. Pots tornar abans quan vulguis. Després cal esperar <b>{pause_cooldown_days} dies</b> per demanar-ne una altra.</p><h2>🎁 Codi d'amic</h2><p>Cada jugador té un codi personal (menú ☰). Si un amic s'apunta amb el teu enllaç o el teu codi i, ja amb el correu confirmat, cuida la seva mascota durant <b>{invite_days} dies diferents</b>, tots dos guanyeu <b>{invite_reward} estones</b>. Cada jugador pot cobrar com a màxim <b>{invite_cap} premis</b>, i cada compte només pot fer servir un codi.</p><h2>🧒 Mode convidat</h2><p>Pots jugar sense registrar-te: tries una mascota i comences. Com a convidat cuides una sola mascota i fas servir el Súper bàsic, el rebost i el diari. La Plaça, les amistats, la Clínica, la Perruqueria, l'Escola, les Vacances, els Accessoris i el codi d'amic es desbloquegen en crear el teu compte, sense perdre la mascota. La sessió es guarda 30 dies al navegador: si n'esborres les dades, o passen <b>14 dies sense entrar</b>, el compte de convidat i la seva mascota desapareixen.</p><h2>El teu compte</h2><p>Pots esborrar el teu compte des del menú ☰: escrius el nom d'una de les teves mascotes i ho confirmes amb un enllaç que et ve al correu. S'esborren les teves dades i les teves mascotes passen a la protectora, on altres jugadors les poden adoptar.</p><h2>Benestar</h2><p>El joc mesura quant de temps el tens obert, només per cuidar de tu: si portes molta estona, t'ho direm amb un avís amable. Aquesta informació només la veu l'administració i no canvia res de la teva mascota.</p><h2>Estones</h2><p>Comences amb {start_ratos}. En adoptar la teva primera mascota cobres una paga de {pay_weekly} estones, i després una altra cada 7 dies. Pots arribar a −{overdraft} estones per al que és essencial (tractament, clínica, protectora).</p>""",
    },
    "en": {
        "title": "Rules · Mascotas", "back": "← Back to the game", "h1": "📜 Game rules",
        "species": {"cat": "Cat", "dog": "Dog", "rabbit": "Rabbit"}, "needs": {"food": "eat", "water": "drink", "clean": "clean", "move": "move"},
        "body": """<p>The owner can make mistakes, overdo it or neglect, and the pet suffers the consequences. We warn you about what matters (you have the 🔔 inbox), but the game does not decide for you.</p>
<h2>Adopting</h2><ul><li>You choose species, sex, age and name. A baby takes {adult_days} days to become an adult.</li>
<li>While you have a pet that is not an adult, you cannot adopt another. Maximum 3 pets.</li><li>To adopt another, your pets must have the licence.</li></ul>
<h2>Needs (every day)</h2><ul>{targets}</ul><p>The day changes at <b>00:00 (Madrid time)</b>, no matter what time you cared for your pet yesterday. Between one care and the next, the pet needs a pause of {action_pause_seconds} seconds (eating, drinking, cleaning…). Eating, drinking and cleaning use up a portion from your <b>pantry</b>, even when you overdo it.</p>
<h2>🛒 Supermarket and pantry</h2><ul><li>You shop at the Supermarket with a cart: you choose, pay, and what you bought goes to the pantry. You choose how many portions to take (for 1, 2… 7 days or more) and pay per portion: food {price_food} moments, hygiene {price_clean}, water {price_water}.</li>
<li>Water is free, but you have to go and load it.</li><li>If you run out of food or cleaning supplies, there is an <b>emergency portion</b> for {emergency_price} moments.</li>
<li>⚠️ The supermarket also sells things for people (🧑) and household cleaning (🏠). They are not suitable for animals: if you give them to a pet, it gets ill (poisoning).</li><li>There are also accessories (collar, cage, hat, coat): you buy them here and put them on at 🏘️ Places → 🎀 Accessories.</li></ul>
<p>🏃 For the time spent walking your pet you earn <b>{reward_move} moment</b>, at most once a day per pet. If you overdo the walking, <b>{penalty_move}</b> are taken away.</p>
<h2>If you overdo it</h2><p>Pressing a need that is already covered is an excess. Today's excesses are counted:</p>
<ol><li>«I'm already full!», with no consequences.</li><li>It falls ill (indigestion, irritation or overexertion). Treatment costs {treat_cost} moments.</li><li>It goes to the clinic.</li></ol>
<h2>If you neglect</h2><ul><li>More than {late} hours without attending to a need: orange dot. More than {very_late}: red.</li>
<li>{neglect_ill} hours: it falls ill from neglect (treatment gives it a fresh start).</li><li>{neglect_clinic} hours: it goes to the clinic.</li></ul>
<h2>💗 Affection</h2><ul><li>Each pet has an affection level from 0 to 100. It drops about {affection_decay} points a day ({affection_decay_company} if it lives with another pet that keeps it company).</li>
<li>🤗 <b>Petting</b> is free and gives {affection_pet} points. 🎾 The <b>ball game</b> is played with a ball from the Supermarket (🧸 Toys aisle) that gives {ball_games} games: you throw {ball_throws} times and for each one the pet catches, you earn {affection_catch} points.</li>
<li>If it is already at the maximum, it complains («I've had enough cuddles!») and nothing else happens.</li>
<li>With zero affection it is <b>sad</b>: it gives no walk reward.</li></ul>
<h2>🏛️ Square and friendships</h2><ul><li>The Square shows other players' pets that have a <b>chip</b>, with their owner's alias. Without a chip, a pet has no social life.</li>
<li>🏘️ The <b>Neighbourhood</b> pets always live in the Square: they accept your friendship at once (up to {residents_max} friendships with you each), but they do not play or meet up.</li>
<li>Friendship is between pets: you ask one to be friends and its owner accepts or declines. Requests expire after {invitation_hours} hours.</li><li>📣 <b>Social life and medals:</b> the Square shows in “Social life” the recent achievements of pets with a chip (learning a command, the diploma, affection 100, ping-pong wins, accessories, friendships and days at home) for 60 days. Each tile carries that pet's 3 newest medals.</li><li>💬 <b>Messages between friends:</b> on a friend's card you can write to her by choosing a phrase from a list (greetings, encouragement, invitations to play). Only between friends with a chip. At most {chat_daily} messages a day to each friend and {chat_unanswered} in a row without a reply: once she answers (or {chat_window_days} days pass) you can write to her again. Messages are deleted after {chat_keep_days} days.</li></ul>
<h2>☕ Meetups between friends</h2><ul><li>Friend pets can meet up if both have a chip and the vaccine for their stage and are neither ill nor at the clinic. Each pet can have one meetup of each type per day.</li>
<li><b>Virtual</b>, whenever you like: each pet earns {meet_virtual_affection} affection and whoever proposes it earns {meet_virtual_ratos} moment.</li>
<li><b>Online</b>, if your friend's owner is playing right now: the invitation reaches them and they have 5 minutes to accept. Each pet earns {meet_online_affection} affection and each player earns {meet_online_ratos} moments.</li></ul>
<h2>Accessories</h2><ul>
<li>Each pet can wear up to 2 accessories at a time, and only those for its species: collar (cats and dogs), cage (rabbits), coat (dogs) and hat (all).</li>
<li>With an accessory on, affection drops more slowly: {acc_decay_own} points less per day with a collar, cage or coat, and {acc_decay_hat} with the hat.</li>
<li>They are shown next to its name, also in the Square. When you take it off, it goes back to your pantry.</li></ul>
<h2>Ping-pong</h2><ul>
<li>Between two friend pets, with both owners online. One invites and the other has 5 minutes to accept.</li>
<li>It is played in two halves of {pong_points} points: in the first one pet serves and in the second, the other. Whoever wins more halves wins the game; if each wins one, it is a draw.</li>
<li>The first {pong_free_games} games of the day for each pair (draws do not count): each pet earns {pong_affection} affection and each player earns {pong_ratos} moments. Whoever wins the game gets {pong_win_affection} affection and {pong_win_ratos} moments more.</li>
<li>You can keep playing as much as you like, and the loser can ask for a rematch, but from then on only each half won is rewarded: {pong_round_affection} affection and {pong_round_ratos} moments.</li>
<li>If someone leaves the game for more than 10 seconds, they lose and whoever stays collects the base prize.</li></ul>
<h2>🏥 Chip, vaccine and licence (the «Clinic» button of each pet)</h2><ul>
<li>They are bought at the <b>Supermarket, 💊 Pharmacy aisle</b>, and applied from the pet's «Clinic» button.</li>
<li><b>Chip</b> ({price_chip} moments, once in a lifetime): with a chip, the pet is never fully lost at the shelter; without one, it is lost after {shelter_lost_days} days.</li>
<li><b>Vaccine</b> ({price_vaccine} moments): valid for the current life stage (baby, young, adult). When the stage changes, you must vaccinate again.</li>
<li><b>Licence</b> ({price_license} moments, once in a lifetime): requires a chip and a valid vaccine. Without a licence on your pets, you cannot adopt more.</li></ul>
<h2>🦠 Viruses and epidemics</h2><p>Every {outbreak_min_days} to {outbreak_max_days} days an outbreak arrives in the game. A <b>virus</b> infects half of the unvaccinated pets; an <b>epidemic</b>, all of them. Vaccinated pets are immune. A pet ill with a virus or epidemic that goes {outbreak_clinic_hours} hours without treatment is admitted to the clinic.</p>
<h2>Clinic</h2><p>It does not come out on its own: you have to pay <b>{clinic_base} moments + {clinic_per_day} for each full day</b> inside. After {clinic_to_shelter_days} days it moves to the shelter.</p>
<h2>Shelter</h2><p>It is recovered by paying <b>{shelter_base} moments + {shelter_per_day} for each full day</b>. After {shelter_lost_days} days it is lost forever.</p><p>Separately, in 🏘️ Places → 🏠 Shelter, pets whose keeper left the game wait for a home: they look after themselves until someone adopts them (free, with the same adoption rules).</p>
<h2>🏘️ Places</h2><p>Clinic, Supermarket, Pantry, Accessories, Groomer, School, Holidays and Shelter.</p><h2>🎓 School</h2><p>In 🏘️ Places → 🎓 School, a healthy, happy pet at home can go to class once a day. The class is bought first at the 🛒 Supermarket (🎟️ Services) for <b>{school_cost} moments</b>. There are four commands (Sit, Shake paw, Stay and Come) and each is learned after <b>{school_passes} classes</b> passed. Sit and Shake paw are practised with the game “Copy the gesture”: you watch a sequence of gestures and repeat it (1 mistake allowed). Stay and Come use “Treat on time”: a marker slides from side to side and you press “Treat” when it is in the green zone; there are 3 tries and 2 hits pass the class (the green zone gets a little narrower as it learns). There is never punishment: if it does not work, try another day, and each class gives <b>{school_affection}</b> points of affection. With all four commands comes the 🎓 diploma, shown on its name and in the Plaza, which slows affection loss by <b>{school_slow}</b> point per day.</p><h2>✂️ Groomer</h2><p>In 🏘️ Places → ✂️ Groomer, a healthy pet at home can have a wash and cut. You buy it first at the 🛒 Supermarket (🎟️ Services) for <b>{groom_cost} moments</b> and use it at the groomer: its affection goes up <b>{groom_affection}</b> points and for <b>{groom_effect_days} days</b> it is “Groomed” (✂️): affection drops <b>{groom_slow}</b> points less per day. You must wait <b>{groom_cooldown_days} days</b> to go back.</p><h2>📧 Email alerts</h2><p>If more than two days go by without anyone looking after your pet, we send you a single email before it falls ill. Only if your email is confirmed and you have not been in the game for the last few hours. You can turn it off in the ☰ menu → “Email alerts”.</p><p>If you create your account and do not adopt a pet, we write at most twice (after 24 hours and three days later) to remind you that a pet is waiting for a home.</p><h2>🏖️ Holidays</h2><p>If you are going away, from 🏘️ Places → 🏖️ Holidays you can send a healthy pet on holiday. Days are bought first at the 🛒 Supermarket (🎟️ Services) at <b>{pause_cost_day} moments per day</b>; the ones you do not use stay in the pantry. A break lasts up to <b>{pause_max_days} days</b>. While it lasts, the pet does not deteriorate or fall ill, but it does not gain affection or moments either, and it stays at home. Its age and its vaccine keep counting. You can bring it back earlier whenever you like. Afterwards you must wait <b>{pause_cooldown_days} days</b> before asking for another break.</p><h2>🎁 Friend code</h2><p>Every player has a personal code (☰ menu). If a friend signs up with your link or your code and, with their email confirmed, cares for their pet on <b>{invite_days} different days</b>, you both earn <b>{invite_reward} moments</b>. Each player can collect at most <b>{invite_cap} rewards</b>, and each account can only use one code.</p><h2>🧒 Guest mode</h2><p>You can play without signing up: pick a pet and start. As a guest you look after one pet and use the basic Supermarket, the pantry and the diary. The Square, friendships, the Clinic, the Groomer, the School, Holidays, Accessories and the friend code unlock when you create your account, without losing your pet. The session is kept for 30 days in your browser: if you clear its data, or <b>14 days go by without you coming in</b>, the guest account and its pet disappear.</p><h2>Your account</h2><p>You can delete your account from the ☰ menu: you type the name of one of your pets and confirm with a link sent to your email. Your data is deleted and your pets go to the shelter, where other players can adopt them.</p><h2>Wellbeing</h2><p>The game measures how long you keep it open, only to look after you: if you have been playing for a long time, we will tell you with a friendly notice. Only the administration sees this, and it changes nothing about your pet.</p><h2>Moments</h2><p>You start with {start_ratos}. When you adopt your first pet you collect a pay of {pay_weekly} moments, and another every 7 days. You can go down to −{overdraft} moments for essentials (treatment, clinic, shelter).</p>""",
    },
}


def _values(cfg: dict | None = None) -> dict:
    p = pets
    hours = lambda td: int(td.total_seconds() // 3600)  # noqa: E731
    v = dict(p.CFG if cfg is None else cfg)
    v["residents_max"] = residents.MAX_FRIENDSHIPS_PER_PLAYER
    import chat
    v.update(chat_daily=chat.DAILY_PER_FRIEND, chat_unanswered=chat.MAX_UNANSWERED, chat_window_days=chat.UNANSWERED_WINDOW.days, chat_keep_days=chat.KEEP.days)
    v.update(adult_days=p.ADULT_DAYS, ball_throws=p.BALL["throws"], late=hours(p.LATE), very_late=hours(p.VERY_LATE), neglect_ill=hours(p.NEGLECT_ILL), neglect_clinic=hours(p.NEGLECT_CLINIC),
             invitation_hours=int(plaza.INVITATION_TTL.total_seconds() // 3600), outbreak_clinic_hours=hours(p.OUTBREAK_ILL_TO_CLINIC), clinic_to_shelter_days=p.CLINIC_TO_SHELTER.days,
             shelter_lost_days=p.SHELTER_TO_LOST.days)
    return v


def _body(lang: str, cfg: dict | None = None) -> tuple[dict, str]:
    t = TEXT.get(lang) or TEXT["es"]
    values = _values(cfg)
    values["targets"] = "".join(f"<li><b>{t['species'][k]}</b>: " + ", ".join(f"{t['needs'][n]} {v}" for n, v in needs.items()) + "</li>" for k, needs in pets.TARGETS.items())
    return t, t["body"].format(**values)


def markdown(lang: str = "es") -> str:
    """The same rules as plain Markdown, with the default values of the game. REGLAS.md is generated from this."""
    t, body = _body(lang, {k: v[1] for k, v in pets.SETTINGS.items()})
    body = re.sub(r"<ol>(.*?)</ol>", lambda m: "\n".join(f"{n}. {x.strip()}" for n, x in enumerate(re.findall(r"<li>(.*?)</li>", m.group(1), re.S), 1)) + "\n", body, flags=re.S)
    body = re.sub(r"<h2>(.*?)</h2>", r"\n## \1\n", body)
    body = re.sub(r"<li>(.*?)</li>", lambda m: "\n- " + m.group(1).strip() + "\n", body, flags=re.S)
    body = re.sub(r"</?(?:ul)>", "\n", body)
    body = re.sub(r"<p>(.*?)</p>", r"\n\1\n", body, flags=re.S)
    body = re.sub(r"</?b>", "**", body)
    body = _html.unescape(re.sub(r"<[^>]+>", "", body))
    body = re.sub(r"\n{2,}(?=- |\d+\. )", "\n", re.sub(r"\n{3,}", "\n\n", body))
    body = re.sub(r"(?<=\n)(- [^\n]*)\n\n(?=- )", r"\1\n", body).strip()
    return f"# {t['h1'].replace('📜 ', '')}\n\n> Generado desde `rules.py` (la página /normas del juego). No se edita a mano: `python rules.py`.\n\n{body}\n"


def render(lang: str) -> str:
    t = TEXT.get(lang) or TEXT["es"]
    lang = lang if lang in TEXT else "es"
    values = _values()
    values["targets"] = "".join(f"<li><b>{t['species'][k]}</b>: " + ", ".join(f"{t['needs'][n]} {v}" for n, v in needs.items()) + "</li>" for k, needs in pets.TARGETS.items())
    langs = " ".join(f'<a href="/normas?lang={code}">{code.upper()}</a>' if code != lang else f"<b>{code.upper()}</b>" for code in TEXT)
    head = HEAD.format(lang=lang, title=t["title"], back=t["back"], h1=t["h1"], langs=langs)
    return head + t["body"].format(**values) + "\n</main></body></html>"


if __name__ == "__main__":
    Path(__file__).with_name("REGLAS.md").write_text(markdown("es"), encoding="utf-8", newline="\n")
