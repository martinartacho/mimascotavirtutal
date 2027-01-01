"""Traducción de los textos que genera el servidor (errores, diario, avisos...).

El juego guarda y genera todo en español; aquí se traduce al leerlo, según el idioma de quien lo mira.
Cada entrada es (español, catalán, inglés). {s} = texto variable, {n} = número; en la traducción se usan {1}, {2}...
Un "=" delante = el texto entero debe ser exactamente eso. Sin "=" = fragmento dentro de un texto.
"""
from __future__ import annotations

import re
from typing import Any

LANGS = ("es", "ca", "en")

ENTRIES: list[tuple[str, str, str]] = [
    ("{s} tiene que estar {sano|sana} y en casa para ir a la escuela.", "{1} ha d'estar {sa|sana} i a casa per anar a l'escola.", "{1} must be healthy and at home to go to school."),
    ("{s} está triste: dale afecto antes de llevar{lo|la} a la escuela.", "{1} està {trist|trista}: dóna-li afecte abans de portar-{lo|la} a l'escola.", "{1} is sad: give it some affection before taking it to school."),
    ("{s} ya ha tenido su clase de hoy: mañana, más.", "{1} ja ha tingut la seva classe d'avui: demà, més.", "{1} has already had today's class: more tomorrow."),
    ("Esa orden todavía no se puede practicar.", "Aquesta ordre encara no es pot practicar.", "That command cannot be practised yet."),
    ("{s} ya sabe «{s}».", "{1} ja sap «{2}».", "{1} already knows “{2}”."),
    ("Primero compra una «Clase de adiestramiento» en el 🛒 Súper (🎟️ Servicios): {n} ratos.", "Primer compra una «Classe d'ensinistrament» al 🛒 Súper (🎟️ Serveis): {1} estones.", "First buy a “Training class” at the 🛒 Supermarket (🎟️ Services): {1} moments."),
    ("No hay ninguna clase empezada.", "No hi ha cap classe començada.", "No class has been started."),
    ("Clase de «{s}»: no estaban atentos. Afecto {n}.", "Classe de «{1}»: no estaven atents. Afecte {2}.", "Class “{1}”: they were not paying attention. Affection {2}."),
    ("Aprendió la orden «{s}».", "Va aprendre l'ordre «{1}».", "Learned the command “{1}”."),
    ("¡Se diplomó en la escuela de adiestramiento!", "Es va diplomar a l'escola d'ensinistrament!", "Graduated from the training school!"),
    ("Clase de «{s}»: bien. Afecto {n}.", "Classe de «{1}»: bé. Afecte {2}.", "Class “{1}”: well done. Affection {2}."),
    ("Clase de «{s}»: hoy no ha salido. Afecto {n}.", "Classe de «{1}»: avui no ha sortit. Afecte {2}.", "Class “{1}”: it did not work today. Affection {2}."),
    ("{s} tiene que estar {sano|sana} y en casa para ir a la peluquería.", "{1} ha d'estar {sa|sana} i a casa per anar a la perruqueria.", "{1} must be healthy and at home to go to the groomer."),
    ("{s} podrá volver a la peluquería dentro de {n} días.", "{1} podrà tornar a la perruqueria d'aquí a {2} dies.", "{1} can go back to the groomer in {2} days."),
    ("Baño y corte en la peluquería ({n} ratos). Afecto +{n}.", "Bany i tall a la perruqueria ({1} estones). Afecte +{2}.", "Wash and cut at the groomer ({1} moments). Affection +{2}."),
    ("Baño y corte en la peluquería. Afecto +{n}.", "Bany i tall a la perruqueria. Afecte +{1}.", "Wash and cut at the groomer. Affection +{1}."),
    ("Primero compra un «Baño y corte» en el 🛒 Súper (🎟️ Servicios): {n} ratos.", "Primer compra un «Bany i tall» al 🛒 Súper (🎟️ Serveis): {1} estones.", "First buy a “Wash and cut” at the 🛒 Supermarket (🎟️ Services): {1} moments."),
    ("Para {n} días de vacaciones compra los que te falten en el 🛒 Súper (🎟️ Servicios): {n} ratos cada uno.", "Per a {1} dies de vacances compra els que et falten al 🛒 Súper (🎟️ Serveis): {2} estones cadascun.", "For {1} days of holiday buy the ones you are missing at the 🛒 Supermarket (🎟️ Services): {2} moments each."),
    ("Eso es un servicio: se usa desde 🏘️ Lugares (✂️ Peluquería o 🏖️ Vacaciones).", "Això és un servei: s'utilitza des de 🏘️ Llocs (✂️ Perruqueria o 🏖️ Vacances).", "That is a service: it is used from 🏘️ Places (✂️ Groomer or 🏖️ Holidays)."),
    ("{s} ya está de vacaciones.", "{1} ja és de vacances.", "{1} is already on holiday."),
    ("{s} tiene que estar {sano|sana} y en casa para irse de vacaciones.", "{1} ha d'estar {sa|sana} i a casa per anar de vacances.", "{1} must be healthy and at home to go on holiday."),
    ("{s} podrá volver a irse de vacaciones dentro de {n} días.", "{1} podrà tornar d'anar de vacances d'aquí a {2} dies.", "{1} can go on holiday again in {2} days."),
    ("Elige entre 1 y {n} días.", "Tria entre 1 i {1} dies.", "Choose between 1 and {1} days."),
    ("{s} no está de vacaciones.", "{1} no és de vacances.", "{1} is not on holiday."),
    ("{s} está de vacaciones: vuelve a casa para atender{lo|la}.", "{1} és de vacances: torna a casa per atendre-{lo|la}.", "{1} is on holiday: bring it home to look after it."),
    ("{s} está de vacaciones.", "{1} és de vacances.", "{1} is on holiday."),
    ("Se fue de vacaciones {n} días ({n} ratos).", "Se'n va anar de vacances {1} dies ({2} estones).", "Went on holiday for {1} days ({2} moments)."),
    ("Se fue de vacaciones {n} días.", "Se'n va anar de vacances {1} dies.", "Went on holiday for {1} days."),
    ("Volvió de vacaciones.", "Va tornar de vacances.", "Came back from holiday."),
    ("{s} es del Vecindario: solo hace amistades, no sale de casa.", "{1} és del Veïnat: només fa amistats, no surt de casa.", "{1} lives in the Neighbourhood: it only makes friends, it does not go out."),
    ("{s} es del Vecindario: solo hace amistades, no juega.", "{1} és del Veïnat: només fa amistats, no juga.", "{1} lives in the Neighbourhood: it only makes friends, it does not play."),
    ("{s} ya ha quedado con mucha gente y no puede hacer más amistades contigo.", "{1} ja ha quedat amb molta gent i no pot fer més amistats amb tu.", "{1} has already met a lot of people and cannot make more friends with you."),
    ("lo que has escrito no coincide", "el que has escrit no coincideix", "what you typed does not match"),
    ("esa mascota ya no está en la protectora", "aquesta mascota ja no és a la protectora", "that pet is no longer at the shelter"), ("elige un nombre de 1 a 20 letras", "tria un nom d'1 a 20 lletres", "choose a name of 1 to 20 letters"), ("Llegó a la protectora: su cuidador se fue del juego.", "Va arribar a la protectora: el seu cuidador va marxar del joc.", "Arrived at the shelter: its keeper left the game."), ("{Adoptado|Adoptada} de la protectora.", "{Adoptat|Adoptada} de la protectora.", "Adopted from the shelter."),
    ("la cuenta de administración no se puede borrar", "el compte d'administració no es pot esborrar", "the administration account cannot be deleted"), ("contraseña incorrecta", "contrasenya incorrecta", "wrong password"),
    ("verifica tu correo para jugar", "verifica el teu correu per jugar", "verify your email to play"), ("el enlace no es válido o ha caducado", "l'enllaç no és vàlid o ha caducat", "the link is not valid or has expired"), ("espera un minuto antes de pedir otro correo", "espera un minut abans de demanar un altre correu", "wait a minute before asking for another email"), ("la contraseña necesita 8 o más caracteres", "la contrasenya necessita 8 o més caràcters", "the password needs 8 or more characters"),
    # --- palabras sueltas que entran como {s} ---
    ("=un virus", "un virus", "a virus"), ("=una epidemia", "una epidèmia", "an epidemic"),
    ("=empacho", "indigestió", "indigestion"), ("=hinchazón", "inflor", "bloating"), ("=irritación", "irritació", "irritation"), ("=sobreesfuerzo", "sobreesforç", "overexertion"),
    ("=descuido", "descuit", "neglect"), ("=intoxicación", "intoxicació", "poisoning"), ("=virus", "virus", "virus"), ("=epidemia", "epidèmia", "epidemic"),
    ("=comer", "menjar", "eating"), ("=beber", "beure", "drinking"), ("=limpiar", "netejar", "cleaning"), ("=mover", "moure", "moving"), ("=caricias", "carícies", "petting"), ("=Caricias", "Carícies", "Petting"),
    ("=comiendo", "menjant", "eating"), ("=bebiendo", "bevent", "drinking"), ("=limpiando", "netejant", "cleaning"), ("=moviéndose", "movent-se", "moving"), ("=recibiendo caricias", "rebent carícies", "being petted"),
    ("=comida", "menjar", "food"), ("=agua", "aigua", "water"), ("=limpieza", "neteja", "cleaning"),
    ("=gato", "gat", "cat"), ("=perro", "gos", "dog"), ("=conejo", "conill", "rabbit"), ("=gatos", "gats", "cats"), ("=perros", "gossos", "dogs"), ("=conejos", "conills", "rabbits"),
    ("=hembra", "femella", "female"), ("=macho", "mascle", "male"), ("=cría", "cria", "baby"), ("=joven", "jove", "young"), ("=adulto", "adult", "adult"),
    ("=Cría", "Cria", "Baby"), ("=Joven", "Jove", "Young"), ("=Adulto", "Adult", "Adult"), ("=adulta", "adulta", "adult"), ("=Adulta", "Adulta", "Adult"),
    ("=Gato", "Gat", "Cat"), ("=Perro", "Gos", "Dog"), ("=Conejo", "Conill", "Rabbit"), ("=Hembra", "Femella", "Female"), ("=Macho", "Mascle", "Male"),
    ("=virtual", "virtual", "virtual"), ("=en línea", "en línia", "online"),
    ("=Collar", "Collaret", "Collar"), ("=Jaula", "Gàbia", "Cage"), ("=Sombrero", "Barret", "Hat"), ("=Abrigo", "Abric", "Coat"),
    # --- frases de exceso ---
    ("=¡Ya estoy llena, no puedo más!", "Ja estic plena, no en puc més!", "I'm full, I can't take any more!"), ("=¡Ya estoy lleno, no puedo más!", "Ja estic ple, no en puc més!", "I'm full, I can't take any more!"),
    ("=¡No me cabe ni una gota más!", "No hi cap ni una gota més!", "I can't fit another drop!"),
    ("=¡Ya estoy limpia! Si sigues, me irritas la piel.", "Ja estic neta! Si continues, m'irrites la pell.", "I'm already clean! If you keep going, you'll irritate my skin."),
    ("=¡Ya estoy limpio! Si sigues, me irritas la piel.", "Ja estic net! Si continues, m'irrites la pell.", "I'm already clean! If you keep going, you'll irritate my skin."),
    ("=¡Estoy agotada, necesito parar!", "Estic esgotada, necessito parar!", "I'm exhausted, I need to stop!"), ("=¡Estoy agotado, necesito parar!", "Estic esgotat, necessito parar!", "I'm exhausted, I need to stop!"),
    ("=¡Ya estoy llena de mimos!", "Ja estic plena de carícies!", "I've had enough cuddles!"), ("=¡Ya estoy lleno de mimos!", "Ja estic ple de carícies!", "I've had enough cuddles!"),
    ("=¡Estoy agotada de jugar!", "Estic esgotada de jugar!", "I'm worn out from playing!"), ("=¡Estoy agotado de jugar!", "Estic esgotat de jugar!", "I'm worn out from playing!"),
    # --- errores ---
    ("entra con tu cuenta", "entra amb el teu compte", "log in to your account"), ("mascota no encontrada", "mascota no trobada", "pet not found"), ("eso no existe", "això no existeix", "that does not exist"),
    ("solo para administradores", "només per a administradors", "administrators only"), ("solo para cuentas de prueba", "només per a comptes de prova", "test accounts only"),
    ("correo válido, contraseña de 8 o más y alias de 3 a 20 letras", "correu vàlid, contrasenya de 8 o més i àlies de 3 a 20 lletres", "a valid email, a password of 8 or more characters and an alias of 3 to 20 letters"),
    ("ese correo ya está registrado", "aquest correu ja està registrat", "that email is already registered"), ("correo o contraseña incorrectos", "correu o contrasenya incorrectes", "wrong email or password"),
    ("elige especie, sexo, edad y un nombre de 1 a 20 letras", "tria espècie, sexe, edat i un nom d'1 a 20 lletres", "choose a species, sex, age and a name of 1 to 20 letters"),
    ("de 0 a 14 días", "de 0 a 14 dies", "from 0 to 14 days"), ("no hay otro jugador de prueba", "no hi ha cap altre jugador de prova", "there is no other test player"),
    ("los avisos al móvil no están activados en el servidor", "els avisos al mòbil no estan activats al servidor", "phone notifications are not enabled on the server"),
    ("este navegador no es compatible con los avisos", "aquest navegador no és compatible amb els avisos", "this browser does not support notifications"), ("suscripción no válida", "subscripció no vàlida", "invalid subscription"),
    ("el valor debe estar entre {n} y {n}", "el valor ha d'estar entre {1} i {2}", "the value must be between {1} and {2}"),
    ("Ya tienes {n} mascotas.", "Ja tens {1} mascotes.", "You already have {1} pets."),
    ("Para adoptar otra mascota, {s} necesita la licencia (en 🏥 Clínica).", "Per adoptar una altra mascota, {1} necessita la llicència (a la 🏥 Clínica).", "To adopt another pet, {1} needs the licence (at the 🏥 Clinic)."),
    ("Podrás adoptar otra cuando {s} sea adulto (en {n} días).", "Podràs adoptar-ne una altra quan {1} sigui adult (d'aquí a {2} dies).", "You can adopt another when {1} is an adult (in {2} days)."),
    ("🧪 Aviso de prueba de {s}.", "🧪 Avís de prova de {1}.", "🧪 Test notification from {1}."),
    ("{s} no está con nosotros ahora mismo.", "{1} no és amb nosaltres ara mateix.", "{1} is not with us right now."),
    ("{s} está {s}: espera {n} s.", "{1} està {2}: espera {3} s.", "{1} is {2}: wait {3} s."),
    ("Exceso de juego: «", "Excés de joc: «", "Too much play: «"), ("Exceso de {s} (nº {n} hoy)", "Excés de {1} (n.º {2} avui)", "Too much {1} (no. {2} today)"), ("Exceso de {s}: «", "Excés de {1}: «", "Too much {1}: «"),
    ("Exceso de {s}", "Excés de {1}", "Too much {1}"),
    ("{s}: afecto {n} → {n}.", "{1}: afecte {2} → {3}.", "{1}: affection {2} → {3}."),
    ("No te quedan partidas de pelota: compra una en el Súper, pasillo 🧸 Juguetes.", "No et queden partides de pilota: compra'n una al Súper, passadís 🧸 Joguines.", "You have no ball games left: buy a ball at the Supermarket, 🧸 Toys aisle."),
    ("Juego de la pelota: la recogió {n} de {n} veces. Afecto {n} → {n}.", "Joc de la pilota: la va recollir {1} de {2} vegades. Afecte {3} → {4}.", "Ball game: caught it {1} out of {2} times. Affection {3} → {4}."),
    ("Todavía no toca cobrar: faltan {n} horas.", "Encara no toca cobrar: falten {1} hores.", "It is not pay day yet: {1} hours to go."),
    ("No tienes ratos suficientes: cuesta {n} y tienes {n}.", "No tens prou estones: costa {1} i en tens {2}.", "You don't have enough moments: it costs {1} and you have {2}."),
    ("Primero necesita el xip.", "Primer necessita el xip.", "It needs the chip first."), ("Necesita la vacuna de su etapa actual.", "Necessita la vacuna de la seva etapa actual.", "It needs the vaccine for its current stage."),
    ("{s} ya tiene el xip.", "{1} ja té el xip.", "{1} already has the chip."), ("{s} ya tiene la vacuna de esta etapa.", "{1} ja té la vacuna d'aquesta etapa.", "{1} already has the vaccine for this stage."),
    ("{s} no está {enfermo|enferma}.", "{1} no està {malalt|malalta}.", "{1} is not ill."), ("{s} no está en la clínica.", "{1} no és a la clínica.", "{1} is not at the clinic."), ("{s} no está en la protectora.", "{1} no és a la protectora.", "{1} is not at the shelter."),
    ("{s} ya está {malo|mala}: cúra{lo|la} primero.", "{1} ja està {malalt|malalta}: cura{'l|-la} primer.", "{1} is already ill: treat it first."),
    ("Eso es un accesorio: se pone desde 🏘️ Lugares → 🎀 Accesorios.", "Això és un accessori: es posa des de 🏘️ Llocs → 🎀 Accessoris.", "That is an accessory: put it on from 🏘️ Places → 🎀 Accessories."),
    ("Eso es un juguete: se usa con el botón 🎾 Juego.", "Això és una joguina: s'usa amb el botó 🎾 Joc.", "That is a toy: use it with the 🎾 Play button."),
    ("Eso se aplica en la 🏥 Clínica de la mascota.", "Això s'aplica a la 🏥 Clínica de la mascota.", "That is applied at the pet's 🏥 Clinic."),
    ("Eso es para su cuidado normal: usa los botones de comer, beber o limpiar.", "Això és per a la seva cura normal: usa els botons de menjar, beure o netejar.", "That is for its normal care: use the eat, drink or clean buttons."),
    ("No te queda de eso en la despensa.", "No et queda d'això al rebost.", "You have none of that left in your pantry."),
    ("No te queda agua en la despensa: ve al Súper (es gratis) y cárgala.", "No et queda aigua al rebost: ves al Súper (és gratis) i carrega'n.", "You have no water left in your pantry: go to the Supermarket (it's free) and load some."),
    ("No te queda {s} en la despensa: ve al Súper o compra una ración de emergencia por {n} ratos.", "No et queda {1} al rebost: ves al Súper o compra una ració d'emergència per {2} estones.", "You have no {1} left in your pantry: go to the Supermarket or buy an emergency portion for {2} moments."),
    ("el carrito está vacío", "el carro és buit", "the cart is empty"), ("producto desconocido", "producte desconegut", "unknown product"),
    ("puedes llevar de 1 a {n} unidades de cada producto", "pots portar d'1 a {1} unitats de cada producte", "you can take from 1 to {1} units of each product"), ("esa ración no existe", "aquesta ració no existeix", "that portion does not exist"),
    ("Ese accesorio no existe.", "Aquest accessori no existeix.", "That accessory does not exist."), ("{s} no es para {s}.", "{1} no és per a {2}.", "{1} is not for {2}."),
    ("{s} ya lleva eso.", "{1} ja porta això.", "{1} is already wearing that."), ("{s} ya lleva {n} accesorios: quítale uno antes.", "{1} ja porta {2} accessoris: treu-li'n un abans.", "{1} is already wearing {2} accessories: take one off first."),
    ("{s} no lleva eso.", "{1} no porta això.", "{1} is not wearing that."),
    ("{s} necesita el xip.", "{1} necessita el xip.", "{1} needs the chip."), ("{s} no está en condiciones de salir.", "{1} no està en condicions de sortir.", "{1} is not fit to go out."),
    ("{s} necesita la vacuna de su etapa.", "{1} necessita la vacuna de la seva etapa.", "{1} needs the vaccine for its stage."), ("No sois {amigos|amigas}.", "No sou {amics|amigues}.", "You are not friends."),
    ("{s} ya ha tenido una quedada {s} hoy.", "{1} ja ha tingut una quedada {2} avui.", "{1} has already had a {2} meetup today."),
    ("Su dueño no está en línea ahora mismo.", "El seu amo no és en línia ara mateix.", "Their owner is not online right now."), ("Su dueño ya no está en línea.", "El seu amo ja no és en línia.", "Their owner is no longer online."),
    ("esa quedada no existe", "aquesta quedada no existeix", "that meetup does not exist"), ("Esa mascota no está en la plaza.", "Aquesta mascota no és a la plaça.", "That pet is not in the square."),
    ("Ya has invitado: espera su respuesta unos minutos.", "Ja has convidat: espera la resposta uns minuts.", "You already sent an invitation: wait a few minutes for the answer."),
    ("Esa invitación ya no existe.", "Aquesta invitació ja no existeix.", "That invitation no longer exists."), ("Esa petición ya no existe.", "Aquesta petició ja no existeix.", "That request no longer exists."),
    ("{s} necesita el xip para hacer vida social (Clínica).", "{1} necessita el xip per fer vida social (Clínica).", "{1} needs the chip to socialise (Clinic)."),
    ("{s} y {s} ya son {amigos|amigas}.", "{1} i {2} ja són {amics|amigues}.", "{1} and {2} are already friends."), ("Ya le pediste la amistad: espera su respuesta.", "Ja li vas demanar l'amistat: espera la resposta.", "You already asked to be friends: wait for the answer."),
    ("Esa partida no es tuya.", "Aquesta partida no és teva.", "That game is not yours."), ("Esa partida no existe.", "Aquesta partida no existeix.", "That game does not exist."),
    ("{s} ya está en una partida.", "{1} ja és en una partida.", "{1} is already in a game."), ("{s} no está en condiciones de jugar.", "{1} no està en condicions de jugar.", "{1} is not fit to play."),
    # --- diario ---
    ("Llegó {s}: se libró gracias a la vacuna.", "Va arribar {1}: se'n va lliurar gràcies a la vacuna.", "{1} arrived: it was spared thanks to the vaccine."),
    ("Llegó {s} y {lo|la} contagió: {s}.", "Va arribar {1} i {el|la} va contagiar: {2}.", "{1} arrived and infected it: {2}."), ("Llegó {s}: esta vez no se contagió.", "Va arribar {1}: aquesta vegada no es va contagiar.", "{1} arrived: it was not infected this time."),
    ("Ingresó en la clínica: 48 horas {enfermo|enferma} sin tratamiento.", "Va ingressar a la clínica: 48 hores {malalt|malalta} sense tractament.", "Admitted to the clinic: 48 hours ill without treatment."),
    ("Enfermó por descuido: 72 horas sin atender alguna necesidad.", "Va emmalaltir per descuit: 72 hores sense atendre alguna necessitat.", "Fell ill from neglect: 72 hours without attending to a need."),
    ("Ingresó en la clínica por descuido: 96 horas sin atender alguna necesidad.", "Va ingressar a la clínica per descuit: 96 hores sense atendre alguna necessitat.", "Admitted to the clinic from neglect: 96 hours without attending to a need."),
    ("Pasó a la protectora tras 7 días en la clínica.", "Va passar a la protectora després de 7 dies a la clínica.", "Moved to the shelter after 7 days at the clinic."),
    ("Se perdió para siempre tras 14 días en la protectora.", "Es va perdre per sempre després de 14 dies a la protectora.", "Lost forever after 14 days at the shelter."),
    ("Le pusieron el xip.", "Li van posar el xip.", "The chip was fitted."), ("{Vacunado|Vacunada} ({s}).", "{Vacunat|Vacunada} ({1}).", "Vaccinated ({1})."), ("Licencia concedida.", "Llicència concedida.", "Licence granted."),
    ("Atención: {s}.", "Atenció: {1}.", "Care: {1}."), ("Paseo del día: +{n} ratos.", "Passeig del dia: +{1} estones.", "Walk of the day: +{1} moments."),
    (" (−{n} ratos).", " (−{1} estones).", " (−{1} moments)."), (" (−{n} ratos)", " (−{1} estones)", " (−{1} moments)"),
    ("Enfermó por exceso: {s}.", "Va emmalaltir per excés: {1}.", "Fell ill from excess: {1}."), ("Ingresó en la clínica por excesos repetidos.", "Va ingressar a la clínica per excessos repetits.", "Admitted to the clinic for repeated excess."),
    ("Tratamiento aplicado: −{n} ratos. Se curó.", "Tractament aplicat: −{1} estones. Es va curar.", "Treatment applied: −{1} moments. It recovered."),
    ("Salió de la clínica tras {n} días: −{n} ratos.", "Va sortir de la clínica després de {1} dies: −{2} estones.", "Left the clinic after {1} days: −{2} moments."),
    ("{Recuperado|Recuperada} de la protectora: −{n} ratos.", "{Recuperat|Recuperada} de la protectora: −{1} estones.", "Recovered from the shelter: −{1} moments."),
    ("{Adoptado|Adoptada}: {s} {s} (historial reconstruido).", "{Adoptat|Adoptada}: {1} {2} (historial reconstruït).", "Adopted: {1} {2} (history rebuilt)."), ("{Adoptado|Adoptada}: {s} {s}, {s}.", "{Adoptat|Adoptada}: {1} {2}, {3}.", "Adopted: {1} {2}, {3}."),
    ("Primera paga por adoptar: +{n} ratos.", "Primera paga per adoptar: +{1} estones.", "First pay for adopting: +{1} moments."),
    ("Enfermó: {s}", "Va emmalaltir: {1}", "Fell ill: {1}"), ("Ingresó en la clínica.", "Va ingressar a la clínica.", "Admitted to the clinic."), ("Pasó a la protectora.", "Va passar a la protectora.", "Moved to the shelter."), ("Se perdió para siempre.", "Es va perdre per sempre.", "Lost forever."),
    ("Le diste «{s}» y enfermó: intoxicación.", "Li vas donar «{1}» i va emmalaltir: intoxicació.", "You gave it «{1}» and it fell ill: poisoning."),
    ("Se pone: {s}.", "Es posa: {1}.", "Puts on: {1}."), ("Se quita: {s}.", "Es treu: {1}.", "Takes off: {1}."),
    ("Quedada {s} con {s} ({s}): afecto +{n}", "Quedada {1} amb {2} ({3}): afecte +{4}", "{1} meetup with {2} ({3}): affection +{4}"),
    (", +{n} ratos para su dueño.", ", +{1} estones per al seu amo.", ", +{1} moments for its owner."),
    ("Ahora es amiga de {s} ({s}).", "Ara és amiga de {1} ({2}).", "Is now friends with {1} ({2})."), ("Ahora es amigo de {s} ({s}).", "Ara és amic de {1} ({2}).", "Is now friends with {1} ({2})."),
    ("Pidió amistad a {s}.", "Va demanar amistat a {1}.", "Asked {1} to be friends."), ("Dejó de ser amiga de {s}.", "Va deixar de ser amiga de {1}.", "Stopped being friends with {1}."), ("Dejó de ser amigo de {s}.", "Va deixar de ser amic de {1}.", "Stopped being friends with {1}."),
    ("Se fue de la partida de ping-pong con {s}.", "Se'n va anar de la partida de ping-pong amb {1}.", "Left the ping-pong game with {1}."),
    ("Ping-pong con {s} ({s}): {s} {n}-{n}. Afecto +{n}, ratos +{n}.", "Ping-pong amb {1} ({2}): {3} {4}-{5}. Afecte +{6}, estones +{7}.", "Ping-pong with {1} ({2}): {3} {4}-{5}. Affection +{6}, moments +{7}."),
    ("=Gana", "Guanya", "Wins"), ("=Pierde", "Perd", "Loses"), ("=Empate", "Empat", "Draw"),
    ("{s} dejó la partida de ping-pong. {s} gana: afecto +{n}, ratos +{n}.", "{1} ha deixat la partida de ping-pong. {2} guanya: afecte +{3}, estones +{4}.", "{1} left the ping-pong game. {2} wins: affection +{3}, moments +{4}."),
    # --- avisos (bandeja y push) ---
    ("☕ {s} ({s}) quedó con {s}: afecto +{n}.", "☕ {1} ({2}) va quedar amb {3}: afecte +{4}.", "☕ {1} ({2}) met up with {3}: affection +{4}."),
    ("🟢 {s} ({s}) te invita a una quedada en línea con {s}. Tienes 5 minutos.", "🟢 {1} ({2}) et convida a una quedada en línia amb {3}. Tens 5 minuts.", "🟢 {1} ({2}) invites you to an online meetup with {3}. You have 5 minutes."),
    ("🟢 {s} ({s}) aceptó la quedada en línea: afecto +{n}, ratos +{n}.", "🟢 {1} ({2}) ha acceptat la quedada en línia: afecte +{3}, estones +{4}.", "🟢 {1} ({2}) accepted the online meetup: affection +{3}, moments +{4}."),
    ("🤝 {s} y {s} ({s}) ya son {amigos|amigas}.", "🤝 {1} i {2} ({3}) ja són {amics|amigues}.", "🤝 {1} and {2} ({3}) are friends now."),
    ("📨 {s} ({s}) quiere ser {amigo|amiga} de {s}. Respóndele en la Plaza.", "📨 {1} ({2}) vol ser {amic|amiga} de {3}. Respon-li a la Plaça.", "📨 {1} ({2}) wants to be friends with {3}. Answer in the Square."),
    ("🏓 {s} ({s}) te invita a una partida de ping-pong con {s}. Tienes 5 minutos.", "🏓 {1} ({2}) et convida a una partida de ping-pong amb {3}. Tens 5 minuts.", "🏓 {1} ({2}) invites you to a game of ping-pong with {3}. You have 5 minutes."),
    ("🎁 Ya cuidas a tu mascota: +{n} ratos por venir con un código de amigo.", "🎁 Ja cuides la teva mascota: +{1} estones per venir amb un codi d'amic.", "🎁 You already care for your pet: +{1} moments for coming with a friend code."),
    ("🎁 {s} ya cuida a su mascota. +{n} ratos.", "🎁 {1} ja cuida la seva mascota. +{2} estones.", "🎁 {1} already cares for their pet. +{2} moments."),
    ("Modo invitado: crea tu cuenta para usar esto.", "Mode convidat: crea el teu compte per fer servir això.", "Guest mode: create your account to use this."),
    ("Modo invitado: crea tu cuenta para comprar esto.", "Mode convidat: crea el teu compte per comprar això.", "Guest mode: create your account to buy this."),
    ("Con una cuenta puedes adoptar más mascotas: en modo invitado solo tienes una.", "Amb un compte pots adoptar més mascotes: en mode convidat només en tens una.", "With an account you can adopt more pets: in guest mode you only have one."),
    ("esta cuenta ya está registrada", "aquest compte ja està registrat", "this account is already registered"),
    ("demasiados invitados desde esta conexión hoy: crea una cuenta o prueba mañana", "massa convidats des d'aquesta connexió avui: crea un compte o prova demà", "too many guests from this connection today: create an account or try tomorrow"),
    ("elige una especie", "tria una espècie", "pick a species"),
    ("ese código de amigo no existe", "aquest codi d'amic no existeix", "that friend code does not exist"),
    ("🏓 {s} ({s}) aceptó el ping-pong. ¡Entra a jugar!", "🏓 {1} ({2}) ha acceptat el ping-pong. Entra a jugar!", "🏓 {1} ({2}) accepted the ping-pong. Come and play!"),
    # --- adopción (textos fijos) ---
    ("=Independiente y limpio. Necesita comer, beber, limpiar y moverse una vez al día.", "Independent i net. Necessita menjar, beure, netejar i moure's una vegada al dia.", "Independent and clean. Needs to eat, drink, clean and move once a day."),
    ("=Cariñoso y activo. Come y bebe una vez al día, pero necesita limpieza y ejercicio dos veces al día.", "Afectuós i actiu. Menja i beu una vegada al dia, però necessita neteja i exercici dues vegades al dia.", "Affectionate and active. Eats and drinks once a day, but needs cleaning and exercise twice a day."),
    ("=Tranquilo y delicado. Come dos veces al día (heno y pienso); beber, limpiar y moverse, una vez al día.", "Tranquil i delicat. Menja dues vegades al dia (fenc i pinso); beure, netejar i moure's, una vegada al dia.", "Calm and delicate. Eats twice a day (hay and pellets); drinks, cleans and moves once a day."),
    ("{s} es del Vecindario: solo hace amistades: no lee mensajes.", "{1} és del Veïnat: només fa amistats: no llegeix missatges.", "{1} lives in the Neighbourhood: it only makes friends and does not read messages."),
    ("Ya has escrito a {s} {n} veces hoy: mañana, más.", "Avui ja has escrit {2} vegades a {1}: demà, més.", "You have already written to {1} {2} times today: more tomorrow."),
    ("Espera a que {s} te responda antes de escribirle otra vez.", "Espera que {1} et respongui abans d'escriure-li una altra vegada.", "Wait for {1} to answer before writing again."),
    ("{s} no puede recibir mensajes ahora.", "{1} no pot rebre missatges ara.", "{1} cannot receive messages right now."),
    ("Has bloqueado a {s}: desbloquéa{lo|la} para escribirle.", "Has bloquejat {1}: desbloqueja-{lo|la} per escriure-li.", "You have blocked {1}: unblock to write to it."),
    ("Escribe algo antes de enviar.", "Escriu alguna cosa abans d'enviar.", "Write something before sending."),
    ("Máximo {n} caracteres.", "Màxim {1} caràcters.", "At most {1} characters."),
    ("Más despacio: espera unos segundos.", "Més a poc a poc: espera uns segons.", "Slow down: wait a few seconds."),
    ("Ese mensaje no existe.", "Aquest missatge no existeix.", "That message does not exist."),
    ("Ese mensaje no se puede enviar: no uses palabras malsonantes, enlaces ni datos de contacto.", "Aquest missatge no es pot enviar: no facis servir paraules malsonants, enllaços ni dades de contacte.", "This message cannot be sent: do not use bad words, links or contact details."),
    ("💬 {s} ({s}) ha escrito a {s}.", "💬 {1} ({2}) ha escrit a {3}.", "💬 {1} ({2}) wrote to {3}."),
    ("Para escribir, confirma antes tu correo.", "Per escriure, confirma primer el teu correu.", "To write, confirm your email first."),
    ("{s} no puede escribir hasta el {s}.", "{1} no pot escriure fins al {2}.", "{1} cannot write until {2}."),
    ("Podrás escribir cuando {s} lleve {n} días en casa y esté {sano|sana}.", "Podràs escriure quan {1} dugui {2} dies a casa i estigui {sa|sana}.", "You will be able to write when {1} has been home for {2} days and is healthy."),
    # --- objetivos y excursiones ---
    ("Lleva a {s} de excursión {s} y encuentra {n} {s}.", "Porta {1} d'excursió {2} i troba {3} {4}.", "Take {1} on a trip {2} and find {3} {4}."),
    ("Necesidades del día cubiertas. Afecto +{n}.", "Necessitats del dia cobertes. Afecte +{1}.", "Needs of the day covered. Affection +{1}."),
    ("Excursión {s}: encontró {n} {s}. Afecto +{n}. Sin puntos: la base de la pirámide está en alarma.", "Excursió {1}: va trobar {2} {3}. Afecte +{4}. Sense punts: la base de la piràmide està en alarma.", "Trip {1}: found {2} {3}. Affection +{4}. No points: the base of the pyramid is in alarm."),
    ("Excursión {s}: encontró {n} {s}. Afecto +{n}, {s} +{n}.", "Excursió {1}: va trobar {2} {3}. Afecte +{4}, {5} +{6}.", "Trip {1}: found {2} {3}. Affection +{4}, {5} +{6}."),
    ("=a la playa", "a la platja", "to the beach"), ("=al campo", "al camp", "to the countryside"), ("=al parque", "al parc", "to the park"),
    ("=Juego de la pelota", "Joc de la pilota", "Ball game"), ("=Quedada virtual", "Quedada virtual", "Virtual meetup"), ("=Quedada en línea", "Quedada en línia", "Online meetup"), ("=Ping-pong", "Ping-pong", "Ping-pong"), ("=Nueva amistad", "Nova amistat", "New friendship"),
    ("=Clase aprobada", "Classe aprovada", "Class passed"), ("=Orden aprendida", "Ordre apresa", "Order learned"), ("=Diploma", "Diploma", "Diploma"),
    ("{s}. Entrenamiento amable +{n}.", "{1}. Entrenament amable +{2}.", "{1}. Gentle training +{2}."),
    ("{s}. Necesidades sociales +{n}.", "{1}. Necessitats socials +{2}.", "{1}. Social needs +{2}."),
    ("{s}. Sin puntos: la base de la pirámide está en alarma.", "{1}. Sense punts: la base de la piràmide està en alarma.", "{1}. No points: the base of the pyramid is in alarm."),
    ("=Necesidades biológicas", "Necessitats biològiques", "Biological needs"), ("=Necesidades emocionales", "Necessitats emocionals", "Emotional needs"), ("=Necesidades sociales", "Necessitats socials", "Social needs"), ("=Entrenamiento amable", "Entrenament amable", "Gentle training"), ("=Retos mentales", "Reptes mentals", "Mental challenges"),
    ("=concha", "petxina", "shell"), ("=conchas", "petxines", "shells"),
    ("=cangrejo", "cranc", "crab"), ("=cangrejos", "crancs", "crabs"),
    ("=pelota", "pilota", "ball"), ("=pelotas", "pilotes", "balls"),
    ("=flor", "flor", "flower"), ("=flores", "flors", "flowers"),
    ("=manzana", "poma", "apple"), ("=manzanas", "pomes", "apples"),
    ("=seta", "bolet", "mushroom"), ("=setas", "bolets", "mushrooms"),
    ("=mariposa", "papallona", "butterfly"), ("=mariposas", "papallones", "butterflies"),
    ("=fresa", "maduixa", "strawberry"), ("=fresas", "maduixes", "strawberries"),
    ("=hoja", "fulla", "leaf"), ("=hojas", "fulles", "leaves"),
    ("=castaña", "castanya", "chestnut"), ("=castañas", "castanyes", "chestnuts"),
    ("=hueso", "os", "bone"), ("=huesos", "ossos", "bones"),
]

_IDX = {"ca": 1, "en": 2}
_SKIP_KEYS = {"body", "name", "alias", "email", "owner", "label", "key", "item", "stage"}
_compiled: dict[str, tuple[dict[str, str], list]] = {}


def _build(es: str, anchor: bool):
    src, n = "", 0
    for part in re.split(r"(\{[sn]\})", es):
        if part == "{s}":
            src += r"([^.!?«»:()\n]+)"
            n += 1
        elif part == "{n}":
            src += r"(-?\d+(?:[.,]\d+)?)"
            n += 1
        else:
            src += re.escape(part)
    if anchor:
        return re.compile("^" + src + "$"), n
    if re.match(r"\w", es[0]):
        src = r"(?<!\w)" + src
    if re.match(r"\w", es[-1]):
        src += r"(?!\w)"
    return re.compile(src), n


_MARK = re.compile(r"\{([^{}|]*)\|([^{}|]*)\}")


def gender(text: str, sex: str | None) -> str:
    """Resolve the {masculine|feminine} marks of a text for a pet of this sex."""
    return _MARK.sub(lambda m: m.group(2) if sex == "f" else m.group(1), text)


def gender_pair(text: str, a: str | None, b: str | None) -> str:
    return gender(text, "f" if a == "f" and b == "f" else "m")


def _expand(entry: tuple[str, str, str]) -> list[tuple[str, str, str]]:
    if not any(_MARK.search(part) for part in entry):
        return [entry]
    return [tuple(gender(part, sx) for part in entry) for sx in ("m", "f")]  # type: ignore[misc]


def _prepare(lang: str):
    if lang in _compiled:
        return _compiled[lang]
    idx = _IDX[lang]
    exact: dict[str, str] = {}
    anchored: list = []
    frags: list = []
    for entry in (e for raw in ENTRIES for e in _expand(raw)):
        es, to = entry[0], entry[idx]
        if es.startswith("="):
            es = es[1:]
            if re.search(r"\{[sn]\}", es):
                rx, n = _build(es, True)
                anchored.append((rx, n, to))
            else:
                exact[es] = to
        else:
            rx, n = _build(es, False)
            frags.append((len(es), rx, n, to))
    frags.sort(key=lambda f: -f[0])
    _compiled[lang] = (exact, [(rx, n, to) for _, rx, n, to in frags], anchored)  # type: ignore[assignment]
    return _compiled[lang]


def tr(text: str, lang: str | None) -> str:
    if lang not in _IDX or not isinstance(text, str) or len(text) < 3:
        return text
    exact, frags, anchored = _prepare(lang)  # type: ignore[misc]
    stripped = text.strip()
    if stripped in exact:
        return text.replace(stripped, exact[stripped])
    cap = lambda c: exact.get(c.strip(), c)  # noqa: E731
    fill = lambda to, groups: re.sub(r"\{(\d)\}", lambda m: cap(groups[int(m.group(1)) - 1]), to)  # noqa: E731
    for rx, n, to in anchored:
        m = rx.match(stripped)
        if m:
            return text.replace(stripped, fill(to, m.groups()))
    outs: list[str] = []
    out = text
    for rx, n, to in frags:
        def repl(m, to=to):
            outs.append(fill(to, m.groups()))
            return "\ue000%d\ue001" % (len(outs) - 1)
        out = rx.sub(repl, out)
    for _ in range(3):
        if "\ue000" not in out:
            break
        out = re.sub("\ue000(\\d+)\ue001", lambda m: outs[int(m.group(1))], out)
    return out


def tr_json(value: Any, lang: str | None, key: str = "") -> Any:
    if lang not in _IDX:
        return value
    if isinstance(value, str):
        return value if key in _SKIP_KEYS else tr(value, lang)
    if isinstance(value, list):
        return [tr_json(v, lang, key) for v in value]
    if isinstance(value, dict):
        return {k: tr_json(v, lang, k) for k, v in value.items()}
    return value


def clean(lang: str | None) -> str:
    return lang if lang in LANGS else "es"
