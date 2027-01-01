/* Traducción de la interfaz. El texto fuente está en español; cada entrada es [español, catalán, inglés].
   {s} = texto variable (nombre...), {n} = número; en la traducción se usan {1}, {2}... según el orden de aparición.
   "=" delante = la frase debe ser todo el texto del nodo. Sin "=" = fragmento dentro de un texto. */
(function () {
  const LANGS = ['es', 'ca', 'en'];
  const qs = new URLSearchParams(location.search);
  const qLang = qs.get('lang') || (qs.has('amic') ? 'ca' : qs.has('friend') ? 'en' : '');
  if (LANGS.includes(qLang)) localStorage.setItem('lang', qLang);
  let lang = localStorage.getItem('lang');
  if (!LANGS.includes(lang)) { const n = (navigator.language || 'es').slice(0, 2); lang = LANGS.includes(n) ? n : 'es'; }
  window.LANG = lang;
  window.LANGS = LANGS;
  document.documentElement.lang = lang;
  window.setLang = l => { localStorage.setItem('lang', l); location.reload(); };
  const MARK = /\{([^{}|]*)\|([^{}|]*)\}/g;
  window.gx = (s, sex) => String(s).replace(MARK, (_, m, f) => (sex === 'f' ? f : m));
  window.gx2 = (s, a, b) => window.gx(s, a === 'f' && b === 'f' ? 'f' : 'm');
  if (lang === 'es') { window.tx = s => s; window.w = s => s; return; }

  const E = [
    ['=📊 Pirámide', '📊 Piràmide', '📊 Pyramid'], ['=Pirámide', 'Piràmide', 'Pyramid'], ['Total: {n} puntos', 'Total: {1} punts', 'Total: {1} points'], ['=Total: 1 punto', 'Total: 1 punt', 'Total: 1 point'],
    ['Verde: lo conseguido hasta hoy. Amarillo: lo conseguido que se ha descuidado. Gris: lo que falta.', 'Verd: el que s\'ha aconseguit fins avui. Groc: el que s\'havia aconseguit i s\'ha descuidat. Gris: el que falta.', 'Green: what has been achieved so far. Yellow: what was achieved and has been neglected. Grey: what is missing.'],
    ['Sin puntos: la base está en alarma.', 'Sense punts: la base està en alarma.', 'No points: the base is in alarm.'], ['=✅ Necesidades de hoy cubiertas', '✅ Necessitats d\'avui cobertes', '✅ Needs of today covered'], ['=🥣 Cubre las necesidades de hoy', '🥣 Cobreix les necessitats d\'avui', '🥣 Cover today\'s needs'],
    ['Ver pirámide', 'Veure la piràmide', 'View pyramid'], ['Aún sin medir.', 'Encara sense mesurar.', 'Not measured yet.'], ['Lleva días sin cuidarse bien:', 'Fa dies que no es cuida bé:', 'Has not been cared for well for days:'], ['de {n} puntos', 'de {1} punts', 'of {1} points'], ['⚠️ La base falla:', '⚠️ La base falla:', '⚠️ The base is failing:'], ['. Mientras no se arregle, lo de arriba no se sostiene.', '. Mentre no s\'arregli, el de dalt no se sosté.', '. Until it is fixed, the floors above cannot hold.'], ['Cada objetivo conseguido suma puntos en un piso. El color dice cómo está hoy, y cambia despacio.', 'Cada objectiu aconseguit suma punts en un pis. El color diu com està avui, i canvia a poc a poc.', 'Each goal reached adds points to a floor. The colour shows how it is today, and changes slowly.'],
    ['Se llena con objetivos de este tipo.', 'S\'omple amb objectius d\'aquest tipus.', 'Filled by goals of this kind.'], ['Cada objetivo conseguido suma puntos en un piso.', 'Cada objectiu aconseguit suma punts en un pis.', 'Each goal reached adds points to a floor.'],
    ['=Salón', 'Saló', 'Living room'], ['=Jardín', 'Jardí', 'Garden'], ['=🛋️ Salón', '🛋️ Saló', '🛋️ Living room'], ['=🌿 Jardín', '🌿 Jardí', '🌿 Garden'],
    ['=Las caricias le dan afecto. Si se pasa de mimos, se empacha.', 'Les carícies li donen afecte. Si es passa de mims, s\'empatxa.', 'Petting gives it affection. Too much petting and it overdoes it.'],
    ['=Las pelotas se compran en el 🛒 Súper, pasillo 🧸 Juguetes.', 'Les pilotes es compren al 🛒 Súper, passadís 🧸 Joguines.', 'Balls are bought at the 🛒 Supermarket, 🧸 Toys aisle.'],
    ['(en {n} h {n} min)', '(d\'aquí a {1} h {2} min)', '(in {1} h {2} min)'], ['(en {n} min)', '(d\'aquí a {1} min)', '(in {1} min)'], ['{n} de {n} hoy', '{1} de {2} avui', '{1} of {2} today'],
    ['=¡Lo has conseguido!', 'Ho has aconseguit!', 'You did it!'], ['=Seguir', 'Continua', 'Continue'],
    ['=Necesidades biológicas', 'Necessitats biològiques', 'Biological needs'], ['=Necesidades emocionales', 'Necessitats emocionals', 'Emotional needs'], ['=Necesidades sociales', 'Necessitats socials', 'Social needs'], ['=Entrenamiento amable', 'Entrenament amable', 'Gentle training'], ['=Retos mentales', 'Reptes mentals', 'Mental challenges'],
    ['=Parque', 'Parc', 'Park'], ['=Campo', 'Camp', 'Countryside'], ['=Playa', 'Platja', 'Beach'], ['=Naturaleza', 'Natura', 'Nature'], ['=Casa y otros', 'Casa i altres', 'Home and more'],
    ['=🎯 Objetivo', '🎯 Objectiu', '🎯 Goal'], ['=Toca los objetos que pide el objetivo.', 'Toca els objectes que demana l\'objectiu.', 'Tap the objects the goal asks for.'], ['=Ir', 'Anar', 'Go'],
    ['⏳ Siguiente objetivo a partir de las', '⏳ Següent objectiu a partir de les', '⏳ Next goal from'], ['Hoy llevas {n}/{n}', 'Avui en portes {1}/{2}', 'Today: {1}/{2}'], ['¡objetivo cumplido!', 'objectiu complert!', 'goal reached!'], ['Afecto +{n}', 'Afecte +{1}', 'Affection +{1}'],
    ['{n} de {n}', '{1} de {2}', '{1} of {2}'],
    ['▶ Jugar ya, sin registrarme', '▶ Juga ara, sense registrar-me', '▶ Play now, no sign-up'], ['🧒 Jugar sin registrarme', '🧒 Jugar sense registrar-me', '🧒 Play without signing up'],
    ['Elige tu mascota y empieza. Podrás crear tu cuenta cuando quieras, sin perderla.', 'Tria la teva mascota i comença. Podràs crear el teu compte quan vulguis, sense perdre-la.', 'Pick your pet and start. You can create your account whenever you like, without losing it.'],
    ['=Anterior', 'Anterior', 'Previous'], ['=Siguiente', 'Següent', 'Next'], ['=Página', 'Pàgina', 'Page'], ['=de', 'de', 'of'],
    ['=Nombre (opcional)', 'Nom (opcional)', 'Name (optional)'], ['=Alias', 'Àlies', 'Alias'], ['🐱 Gato', '🐱 Gat', '🐱 Cat'], ['🐶 Perro', '🐶 Gos', '🐶 Dog'], ['🐰 Conejo', '🐰 Conill', '🐰 Rabbit'],
    ['🧒 Crear mi cuenta', '🧒 Crear el meu compte', '🧒 Create my account'], ['=Crear mi cuenta', 'Crear el meu compte', 'Create my account'],
    ['Guarda tu mascota y desbloquea todo: Plaza, amistades, Clínica, Peluquería, Escuela, Vacaciones y Accesorios. Seguirás con la misma mascota.', 'Guarda la teva mascota i desbloqueja-ho tot: Plaça, amistats, Clínica, Perruqueria, Escola, Vacances i Accessoris. Continuaràs amb la mateixa mascota.', 'Save your pet and unlock everything: Square, friendships, Clinic, Groomer, School, Holidays and Accessories. You keep the same pet.'],
    ['🧒 Modo invitado: crea tu cuenta para guardar tu mascota y desbloquearlo todo. Si borras los datos del navegador, la perderás.', '🧒 Mode convidat: crea el teu compte per guardar la teva mascota i desbloquejar-ho tot. Si esborres les dades del navegador, la perdràs.', '🧒 Guest mode: create your account to save your pet and unlock everything. If you clear your browser data, you will lose it.'],
    ['Modo invitado: crea tu cuenta para usar esto.', 'Mode convidat: crea el teu compte per fer servir això.', 'Guest mode: create your account to use this.'],
    ['🔒 Privacidad y cookies', '🔒 Privacitat i galetes', '🔒 Privacy and cookies'],
    ['📣 Invitar a un amigo', '📣 Convida un amic', '📣 Invite a friend'], ['=Código de amigo (opcional)', 'Codi d\'amic (opcional)', 'Friend code (optional)'], ['🎁 Tu código de amigo:', '🎁 El teu codi d\'amic:', '🎁 Your friend code:'], ['Tú y tu amigo ganáis {n} ratos cuando él haya cuidado su mascota {n} días.', 'Tu i el teu amic guanyeu {1} estones quan ell hagi cuidat la seva mascota {2} dies.', 'You and your friend each earn {1} moments when they have cared for their pet for {2} days.'], ['Premios cobrados:', 'Premis cobrats:', 'Rewards collected:'], ['=Paso', 'Pas', 'Step'], ['🗨️ Ayuda para empezar', '🗨️ Ajuda per començar', '🗨️ Help to get started'], ['=Entendido', 'Entès', 'Got it'],
    ['¡Hola! Tienes {n} ratos: es el dinero del juego, no es dinero real. Adopta tu primera mascota.', 'Hola! Tens {1} estones: són els diners del joc, no són diners reals. Adopta la teva primera mascota.', 'Hi! You have {1} moments: they are the game\'s money, not real money. Adopt your first pet.'],
    ['¡Bien! Ve al 🛒 Súper (en 🏘️ Lugares) y haz tu primera compra: comida e higiene. El agua es gratis, pero hay que cargarla.', 'Bé! Ves al 🛒 Súper (a 🏘️ Llocs) i fes la teva primera compra: menjar i higiene. L\'aigua és gratis, però cal carregar-la.', 'Nice! Go to the 🛒 Supermarket (in 🏘️ Places) and do your first shop: food and hygiene. Water is free, but you have to load it.'],
    ['Ahora cuídala: dale de comer 🍖 y de beber 💧, límpiala 🧼 y sácala a mover 🏃.', 'Ara cuida-la: dona-li menjar 🍖 i beure 💧, neteja-la 🧼 i treu-la a moure\'s 🏃.', 'Now care for it: feed 🍖 and water 💧 it, clean 🧼 it and take it out to move 🏃.'],
    ['¡Genial! Ya sabes lo básico: vuelve cada día y cuídala. Cada semana cobras ratos nuevos.', 'Genial! Ja saps el bàsic: torna cada dia i cuida-la. Cada setmana cobres estones noves.', 'Great! You know the basics: come back every day and care for it. Every week you get new moments.'],
    ['Dale también afecto 💗: usa 🛋️ Salón (caricias) o 🌿 Jardín (pelota), y deja que otras mascotas sean sus amigas. Si pasan los días sin atenderla, el afecto baja.', 'Dóna-li també afecte 💗: usa 🛋️ el Saló (carícies) o 🌿 el Jardí (pilota), i deixa que altres mascotes siguin les seves amigues. Si passen els dies sense atendre-la, l\'afecte baixa.', 'Give it affection too 💗: use 🛋️ Living room (petting) or 🌿 Garden (ball), and let other pets be its friends. If days go by without care, affection drops.'],
    ['En 🏘️ Lugares tienes: 🛋️ Salón, 🌿 Jardín, 🏥 Clínica (xip, vacuna y licencia), 🛒 Súper, 🥫 Despensa, 🎀 Accesorios, ✂️ Peluquería, 🎓 Escuela, 🏖️ Vacaciones y 🏠 Protectora.', 'A 🏘️ Llocs tens: 🛋️ Saló, 🌿 Jardí, 🏥 Clínica (xip, vacuna i llicència), 🛒 Súper, 🥫 Rebost, 🎀 Accessoris, ✂️ Perruqueria, 🎓 Escola, 🏖️ Vacances i 🏠 Protectora.', 'In 🏘️ Places you have: 🛋️ Living room, 🌿 Garden, 🏥 Clinic (chip, vaccine and licence), 🛒 Supermarket, 🥫 Pantry, 🎀 Accessories, ✂️ Grooming, 🎓 School, 🏖️ Holidays and 🏠 Shelter.'],
    ['En la 🏛️ Plaza ves las mascotas de otros jugadores. Para entrar, la tuya necesita el xip (🏥 Clínica). Pide amistad y haced quedadas ☕ o ping-pong 🏓.', 'A la 🏛️ Plaça veus les mascotes d\'altres jugadors. Per entrar, la teva necessita el xip (🏥 Clínica). Demana amistat i feu quedades ☕ o ping-pong 🏓.', 'In the 🏛️ Square you see other players\' pets. To get in, yours needs the chip (🏥 Clinic). Ask for friendship and meet up ☕ or play ping-pong 🏓.'],
    ['Y ya está. Si me necesitas, llámame pulsando mis huellas 🐾. Más ideas en ☰ → 📜 Normas del juego. ¡A jugar!', 'I ja està. Si em necessites, crida\'m prement les meves petjades 🐾. Més idees a ☰ → 📜 Normes del joc. A jugar!', 'And that\'s it. If you need me, call me by tapping my paw prints 🐾. More ideas in ☰ → 📜 Game rules. Let\'s play!'],
    ['Comparte este enlace con tu amigo:', 'Comparteix aquest enllaç amb el teu amic:', 'Share this link with your friend:'], ['📋 Copiar', '📋 Copia', '📋 Copy'], ['✅ Copiado', '✅ Copiat', '✅ Copied'], ['Estoy jugando a Mascotas: cuida de tu propia mascota virtual. ¿Te animas?', 'Estic jugant a Mascotes: cuida la teva pròpia mascota virtual. T\'animes?', 'I\'m playing Pets: take care of your very own virtual pet. Want to join?'], ['Enlace copiado. Pégalo donde quieras.', 'Enllaç copiat. Enganxa\'l on vulguis.', 'Link copied. Paste it wherever you like.'],
    ['⏳ Llevas un buen rato hoy con el juego. Tu mascota está bien cuidada: puedes descansar un poco.', '⏳ Portes una bona estona avui amb el joc. La teva mascota està ben cuidada: pots descansar una mica.', '⏳ You have been playing for a good while today. Your pet is well looked after: you can take a break.'], ['=Entendido', 'Entesos', 'Got it'],
    ['Hay una versión nueva del juego.', 'Hi ha una versió nova del joc.', 'There is a new version of the game.'], ['=Actualizar', 'Actualitza', 'Update'],
    ['Vas a borrar tu cuenta. Tus mascotas pasarán a la protectora. Para continuar, escribe', 'Vas a esborrar el teu compte. Les teves mascotes passaran a la protectora. Per continuar, escriu', 'You are going to delete your account. Your pets will go to the shelter. To continue, type'], ['el nombre de una de tus mascotas:', 'el nom d\'una de les teves mascotes:', 'the name of one of your pets:'], ['estos 4 dígitos:', 'aquests 4 dígits:', 'these 4 digits:'], ['Los dígitos no coinciden.', 'Els dígits no coincideixen.', 'The digits do not match.'],
    ['¿Seguro que quieres borrar tu cuenta? Te enviaremos un correo para confirmarlo. Tus mascotas pasarán a la protectora.', 'Segur que vols esborrar el teu compte? T\'enviarem un correu per confirmar-ho. Les teves mascotes passaran a la protectora.', 'Are you sure you want to delete your account? We will send you an email to confirm it. Your pets will go to the shelter.'], ['Escribe tu contraseña para continuar:', 'Escriu la teva contrasenya per continuar:', 'Type your password to continue:'], ['📧 Te hemos enviado un correo. Abre el enlace para terminar de borrar la cuenta.', '📧 T\'hem enviat un correu. Obre l\'enllaç per acabar d\'esborrar el compte.', '📧 We sent you an email. Open the link to finish deleting the account.'], ['🗑️ Borrar mi cuenta', '🗑️ Esborra el meu compte', '🗑️ Delete my account'], ['Vas a borrar tu cuenta. Tus mascotas pasarán a la protectora para que otros jugadores las adopten. No se puede deshacer.', 'Vas a esborrar el teu compte. Les teves mascotes passaran a la protectora perquè altres jugadors les adoptin. No es pot desfer.', 'You are about to delete your account. Your pets will go to the shelter so other players can adopt them. This cannot be undone.'], ['=Sí, borrar mi cuenta', 'Sí, esborra el meu compte', 'Yes, delete my account'], ['=No, cancelar', 'No, cancel·la', 'No, cancel'],
    ['=Protectora', 'Protectora', 'Shelter'], ['🏠 Protectora', '🏠 Protectora', '🏠 Shelter'], ['Mascotas cuyo cuidador se fue del juego. Aquí las cuidamos hasta que alguien las adopte.', 'Mascotes el cuidador de les quals ha marxat del joc. Aquí les cuidem fins que algú les adopti.', 'Pets whose keeper left the game. We look after them here until someone adopts them.'], ['Ahora mismo no hay ninguna mascota esperando casa.', 'Ara mateix no hi ha cap mascota esperant casa.', 'Right now no pet is waiting for a home.'], ['=Adoptar', 'Adopta', 'Adopt'], ['¿Cómo quieres llamarla? Puedes dejar el nombre que tiene.', 'Com vols dir-li? Pots deixar el nom que té.', 'What do you want to call it? You can keep its name.'], ['🏠 ¡Ya tienes una mascota más!', '🏠 Ja tens una mascota més!', '🏠 You have one more pet!'],
    ['🗑️ Borrar mi cuenta', '🗑️ Esborra el meu compte', '🗑️ Delete my account'], ['¿Seguro que quieres borrar tu cuenta? Se borrarán tus mascotas y tus ratos, y no se puede deshacer.', 'Segur que vols esborrar el teu compte? S\'esborraran les teves mascotes i les teves estones, i no es pot desfer.', 'Are you sure you want to delete your account? Your pets and your moments will be deleted, and this cannot be undone.'], ['Escribe tu contraseña para confirmar:', 'Escriu la teva contrasenya per confirmar:', 'Type your password to confirm:'], ['Tu cuenta ha sido borrada.', 'El teu compte s\'ha esborrat.', 'Your account has been deleted.'],
    ['¿Has olvidado la contraseña?', 'Has oblidat la contrasenya?', 'Forgot your password?'], ['📧 Revisa tu correo', '📧 Revisa el teu correu', '📧 Check your email'], ['Te hemos enviado un enlace de confirmación. Ábrelo para activar tu cuenta. Mira también en spam.', 'T\'hem enviat un enllaç de confirmació. Obre\'l per activar el teu compte. Mira també a l\'spam.', 'We sent you a confirmation link. Open it to activate your account. Check spam too.'], ['=Ya lo he confirmado', 'Ja l\'he confirmat', 'I have confirmed it'], ['=Reenviar correo', 'Reenvia el correu', 'Resend email'], ['🔑 Nueva contraseña', '🔑 Contrasenya nova', '🔑 New password'], ['=Contraseña nueva (mín. 8)', 'Contrasenya nova (mín. 8)', 'New password (min. 8)'], ['=Guardar contraseña', 'Desa la contrasenya', 'Save password'], ['Escribe tu correo arriba y pulsa de nuevo.', 'Escriu el teu correu a dalt i prem de nou.', 'Type your email above and press again.'], ['Si el correo está registrado, te hemos enviado un enlace.', 'Si el correu està registrat, t\'hem enviat un enllaç.', 'If the email is registered, we sent you a link.'], ['Correo enviado. Mira también en spam.', 'Correu enviat. Mira també a l\'spam.', 'Email sent. Check spam too.'], ['Contraseña cambiada. Ya puedes entrar.', 'Contrasenya canviada. Ja pots entrar.', 'Password changed. You can log in now.'], ['Correo confirmado. ¡Ya puedes jugar!', 'Correu confirmat. Ja pots jugar!', 'Email confirmed. You can play now!'],
    // ---- Estructura fija ----
    ['=Súper', 'Súper', 'Supermarket'], ['🛒 Súper', '🛒 Súper', '🛒 Supermarket'], ['💳 Pagar compra', '💳 Pagar la compra', '💳 Pay for purchase'],
    ['=Cerrar', 'Tanca', 'Close'], ['🥫 Despensa', '🥫 Rebost', '🥫 Pantry'], ['=Despensa', 'Rebost', 'Pantry'],
    ['Comer, beber y limpiar gastan una ración cada vez. Se llena comprando en el Súper.', 'Menjar, beure i netejar gasten una ració cada cop. S\'omple comprant al Súper.', 'Eating, drinking and cleaning use up one portion each time. Fill it by shopping at the Supermarket.'],
    ['⚙️ Valores del juego', '⚙️ Valors del joc', '⚙️ Game values'], ['Los cambios valen al instante para todos.', 'Els canvis valen a l\'instant per a tothom.', 'Changes apply instantly to everyone.'],
    ['🎾 Lanza la pelota', '🎾 Llança la pilota', '🎾 Throw the ball'], ['🏓 Ping-pong', '🏓 Ping-pong', '🏓 Ping-pong'], ['=Salir', 'Surt', 'Leave'],
    ['🔁 Otra partida', '🔁 Una altra partida', '🔁 Another game'], ['🔁 Pedir revancha', '🔁 Demanar la revenja', '🔁 Ask for a rematch'],
    ['=Avisos', 'Avisos', 'Notifications'], ['=Menú', 'Menú', 'Menu'],
    ['🧪 Entrar como prueba', '🧪 Entra com a prova', '🧪 Log in as test'], ['=Correo', 'Correu', 'Email'], ['=Contraseña (mín. 8)', 'Contrasenya (mín. 8)', 'Password (min. 8)'],
    ['=Alias (solo para crear cuenta)', 'Àlies (només per crear el compte)', 'Alias (only when creating an account)'], ['=Nombre', 'Nom', 'Name'],
    ['=Entrar', 'Entra', 'Log in'], ['=Crear cuenta', 'Crea un compte', 'Create account'], ['=💰 Cobrar', '💰 Cobra', '💰 Collect'], ['💰 Cobrar {n} ratos', '💰 Cobra {1} estones', '💰 Collect {1} moments'], ['=💰 Cobrar', '💰 Cobra', '💰 Collect'],
    ['paga semanal lista', 'paga setmanal a punt', 'weekly pay ready'], ['próxima paga en {n} d {n} h', 'propera paga d\'aquí a {1} d {2} h', 'next pay in {1} d {2} h'], ['próxima paga en {n} h', 'propera paga d\'aquí a {1} h', 'next pay in {1} h'],
    ['🏘️ Lugares', '🏘️ Llocs', '🏘️ Places'], ['=Clínica', 'Clínica', 'Clinic'], ['=Accesorios', 'Accessoris', 'Accessories'], ['=Peluquería', 'Perruqueria', 'Groomer'], ['=Escuela', 'Escola', 'School'], ['=pronto', 'aviat', 'soon'],
    ['🏛️ Plaza', '🏛️ Plaça', '🏛️ Square'], ['{n} amistades', '{1} amistats', '{1} friends'], ['{n} amistad', '{1} amistat', '{1} friend'],
    ['=Adoptar', 'Adopta', 'Adopt'], ['Cuidados cada día:', 'Cures cada dia:', 'Daily care:'], ['=Sexo', 'Sexe', 'Sex'], ['=Edad', 'Edat', 'Age'],
    ['🧪 Pruebas', '🧪 Proves', '🧪 Tests'], ['Reloj adelantado:', 'Rellotge avançat:', 'Clock moved forward:'], ['h. ⚠️ El reloj es de', 'h. ⚠️ El rellotge és de', 'h. ⚠️ The clock belongs to'],
    ['=todos', 'tots', 'all'], ['los jugadores y no se puede atrasar. Después de avanzar, recarga la otra cuenta.', 'els jugadors i no es pot endarrerir. Després d\'avançar, recarrega l\'altre compte.', 'players and cannot be moved back. After moving forward, reload the other account.'],
    ['=+1 día', '+1 dia', '+1 day'], ['=+3 días', '+3 dies', '+3 days'], ['=+7 días', '+7 dies', '+7 days'], ['=Empezar de cero', 'Començar de zero', 'Start over'], ['📨 Aviso al otro jugador', '📨 Avís a l\'altre jugador', '📨 Notify the other player'],
    ['=Aceptar', 'Accepta', 'Accept'], ['=Jugar', 'Juga', 'Play'], ['=Guardar', 'Desa', 'Save'], ['=Quitar', 'Treu', 'Take off'], ['=Poner', 'Posa', 'Put on'], ['=Cancelar', 'Cancel·la', 'Cancel'],
    ['ratos', 'estones', 'moments'], ['rato', 'estona', 'moment'], ['Afecto', 'Afecte', 'Affection'], ['afecto', 'afecte', 'affection'], ['{n} ratos', '{1} estones', '{1} moments'], ['{n} rato', '{1} estona', '{1} moment'],
    // ---- Menú ----
    ['📖 Diario de {s}', '📖 Diari de {1}', '📖 {1}\'s diary'], ['📲 Avisos en este dispositivo: sí', '📲 Avisos en aquest dispositiu: sí', '📲 Notifications on this device: yes'],
    ['📲 Avisos en este dispositivo: no (bloqueados)', '📲 Avisos en aquest dispositiu: no (bloquejats)', '📲 Notifications on this device: no (blocked)'],
    ['📲 Avisos en este dispositivo: instalar la app', '📲 Avisos en aquest dispositiu: instal·la l\'app', '📲 Notifications on this device: install the app'],
    ['📲 Avisos en este dispositivo: no', '📲 Avisos en aquest dispositiu: no', '📲 Notifications on this device: no'],
    ['Sonido de avisos: sí', 'So dels avisos: sí', 'Notification sound: yes'], ['Sonido de avisos: no', 'So dels avisos: no', 'Notification sound: no'],
    ['🐾 Adoptar una mascota', '🐾 Adopta una mascota', '🐾 Adopt a pet'], ['⚙️ Valores (ratos y precios)', '⚙️ Valors (estones i preus)', '⚙️ Values (moments and prices)'],
    ['📜 Normas del juego', '📜 Normes del joc', '📜 Game rules'], ['🚪 Salir', '🚪 Surt', '🚪 Log out'],
    ['🌐 Idioma:', '🌐 Idioma:', '🌐 Language:'],
    // ---- Tarjeta de la mascota ----
    ['Aún no tienes mascota', 'Encara no tens cap mascota', 'You don\'t have a pet yet'],
    ['Ya no está. Se perdió para siempre.', 'Ja no hi és. Es va perdre per sempre.', 'It is gone. It was lost forever.'],
    ['🏠 Está en la protectora desde hace {n} días.', '🏠 És a la protectora des de fa {1} dies.', '🏠 It has been at the shelter for {1} days.'],
    ['Tiene xip: no se perderá.', 'Té xip: no es perdrà.', 'It has a chip: it won\'t be lost.'], ['Si pasan 14 días, se pierde.', 'Si passen 14 dies, es perd.', 'After 14 days, it is lost.'],
    ['Recuperarla ({n} ratos)', 'Recuperar-la ({1} estones)', 'Get it back ({1} moments)'],
    ['🏥 Está en la clínica desde hace {n} días. Si pasan 7 días, irá a la protectora.', '🏥 És a la clínica des de fa {1} dies. Si passen 7 dies, anirà a la protectora.', '🏥 It has been at the clinic for {1} days. After 7 days, it goes to the shelter.'],
    ['Sacarla de la clínica ({n} ratos)', 'Treure-la de la clínica ({1} estones)', 'Take it out of the clinic ({1} moments)'],
    ['🤒 Está {malo|mala}: {s}.', '🤒 Està {malalt|malalta}: {1}.', '🤒 It is ill: {1}.'], ['💊 Tratamiento ({n} ratos)', '💊 Tractament ({1} estones)', '💊 Treatment ({1} moments)'],
    ['🍽️ Comiendo', '🍽️ Menjant', '🍽️ Eating'], ['💧 Bebiendo', '💧 Bevent', '💧 Drinking'], ['🧼 Limpiando', '🧼 Netejant', '🧼 Cleaning'], ['🏃 Moviéndose', '🏃 Movent-se', '🏃 Moving'], ['🤗 Acariciando', '🤗 Acaronant', '🤗 Petting'], ['=Comiendo', 'Menjant', 'Eating'], ['=Bebiendo', 'Bevent', 'Drinking'], ['=Limpiando', 'Netejant', 'Cleaning'], ['=Moviéndose', 'Movent-se', 'Moving'], ['=Acariciando', 'Acaronant', 'Petting'],
    ['🍽️ Comer', '🍽️ Menjar', '🍽️ Eat'], ['💧 Beber', '💧 Beure', '💧 Drink'], ['🧼 Limpiar', '🧼 Netejar', '🧼 Clean'], ['🏃 Mover', '🏃 Moure', '🏃 Move'],
    ['💗 Afecto', '💗 Afecte', '💗 Affection'], ['· con compañía', '· amb companyia', '· with company'], ['👥 {n} amistades', '👥 {1} amistats', '👥 {1} friends'], ['👥 {n} amistad', '👥 {1} amistat', '👥 {1} friend'],
    ['😢 Está {triste|triste\u200b}: no da el rato del paseo hasta que le des afecto.', '😢 Està {trist|trista}: no dona l\'estona del passeig fins que li donis afecte.', '😢 It is sad: no walk reward until you give it affection.'],
    ['🤗 Caricias', '🤗 Carícies', '🤗 Petting'], ['🎾 Pelota ({n} partidas)', '🎾 Pilota ({1} partides)', '🎾 Ball ({1} games)'],
    ['🦠 Ha llegado {s}. Las mascotas sin vacuna pueden enfermar.', '🦠 Ha arribat {1}. Les mascotes sense vacuna poden emmalaltir.', '🦠 There is {1} going around. Pets without a vaccine can get ill.'],
    ['=un virus', 'un virus', 'a virus'], ['=una epidemia', 'una epidèmia', 'an epidemic'],
    ['=empacho', 'indigestió', 'indigestion'], ['=hinchazón', 'inflor', 'bloating'], ['=irritación', 'irritació', 'irritation'], ['=sobreesfuerzo', 'sobreesforç', 'overexertion'], ['=descuido', 'descuit', 'neglect'], ['=intoxicación', 'intoxicació', 'poisoning'], ['=virus', 'virus', 'virus'], ['=epidemia', 'epidèmia', 'epidemic'],
    ['=gato', 'gat', 'cat'], ['=perro', 'gos', 'dog'], ['=conejo', 'conill', 'rabbit'], ['=hembra', 'femella', 'female'], ['=macho', 'mascle', 'male'],
    ['=cría', 'cria', 'baby'], ['=joven', 'jove', 'young'], ['=adulto', 'adult', 'adult'], ['=adulta', 'adulta', 'adult'], ['=Adulta', 'Adulta', 'Adult'], ['=cria', 'cria', 'baby'],
    ['=Gato', 'Gat', 'Cat'], ['=Perro', 'Gos', 'Dog'], ['=Conejo', 'Conill', 'Rabbit'], ['=Hembra', 'Femella', 'Female'], ['=Macho', 'Mascle', 'Male'], ['=Cría', 'Cria', 'Baby'], ['=Joven', 'Jove', 'Young'], ['=Adulto', 'Adult', 'Adult'],
    ['Independiente y limpio. Necesita comer, beber, limpiar y moverse una vez al día.', 'Independent i net. Necessita menjar, beure, netejar i moure\'s una vegada al dia.', 'Independent and clean. Needs to eat, drink, clean and move once a day.'],
    ['Cariñoso y activo. Come y bebe una vez al día, pero necesita limpieza y ejercicio dos veces al día.', 'Afectuós i actiu. Menja i beu una vegada al dia, però necessita neteja i exercici dues vegades al dia.', 'Affectionate and active. Eats and drinks once a day, but needs cleaning and exercise twice a day.'],
    ['Tranquilo y delicado. Come dos veces al día (heno y pienso); beber, limpiar y moverse, una vez al día.', 'Tranquil i delicat. Menja dues vegades al dia (fenc i pinso); beure, netejar i moure\'s, una vegada al dia.', 'Calm and delicate. Eats twice a day (hay and pellets); drinks, cleans and moves once a day.'],
    [' (adulto en {n} días)', ' (adult d\'aquí a {1} dies)', ' (adult in {1} days)'], [' (ya es adulto)', ' (ja és adult)', ' (already adult)'],
    ['Hasta que sea adulto ({n} días) no podrás adoptar otra mascota.', 'Fins que sigui adult ({1} dies) no podràs adoptar una altra mascota.', 'Until it is an adult ({1} days) you can\'t adopt another pet.'],
    ['Al ser adulto, podrás adoptar otra mascota enseguida.', 'En ser adult, podràs adoptar una altra mascota de seguida.', 'Once it is an adult, you can adopt another pet right away.'],
    ['Elige primero una especie.', 'Tria primer una espècie.', 'Choose a species first.'],
    ['¡Adoptada! Has cobrado tu primera paga: +{n} ratos.', 'Adoptada! Has cobrat la teva primera paga: +{1} estones.', 'Adopted! You collected your first pay: +{1} moments.'], ['¡Adoptada!', 'Adoptada!', 'Adopted!'],
    // ---- Invitaciones ----
    ['🟢 ', '🟢 ', '🟢 '], ['(de {s}) te invita a una quedada en línea con {s}.', '(de {1}) et convida a una quedada en línia amb {2}.', '(from {1}) invites you to an online meetup with {2}.'],
    ['(de {s}) te invita a jugar al ping-pong con {s}.', '(de {1}) et convida a jugar a ping-pong amb {2}.', '(from {1}) invites you to play ping-pong with {2}.'],
    ['(de {s}) quiere ser {amigo|amiga} de {s}.', '(de {1}) vol ser {amic|amiga} de {2}.', '(from {1}) wants to be friends with {2}.'],
    ['Invitación rechazada.', 'Invitació rebutjada.', 'Invitation declined.'], ['Petición rechazada.', 'Petició rebutjada.', 'Request declined.'], ['Petición enviada.', 'Petició enviada.', 'Request sent.'], ['🎉 ¡Ya sois {amigos|amigas}!', '🎉 Ja sou {amics|amigues}!', '🎉 You are friends now!'],
    ['📨 Invitación enviada: en cuanto acepte, empieza la partida.', '📨 Invitació enviada: tan bon punt accepti, comença la partida.', '📨 Invitation sent: the game starts as soon as they accept.'],
    ['📨 Invitación enviada: tiene 5 minutos para aceptar. Cuando acepte, empieza la partida.', '📨 Invitació enviada: té 5 minuts per acceptar. Quan accepti, comença la partida.', '📨 Invitation sent: they have 5 minutes to accept. The game starts when they do.'],
    ['📨 Invitación enviada: tiene 5 minutos para aceptar.', '📨 Invitació enviada: té 5 minuts per acceptar.', '📨 Invitation sent: they have 5 minutes to accept.'],
    ['☕ ¡Quedada hecha! Afecto +{n}, ratos +{n}.', '☕ Quedada feta! Afecte +{1}, estones +{2}.', '☕ Meetup done! Affection +{1}, moments +{2}.'],
    ['🟢 ¡Quedada en línea! Afecto +{n}, ratos +{n}.', '🟢 Quedada en línia! Afecte +{1}, estones +{2}.', '🟢 Online meetup! Affection +{1}, moments +{2}.'],
    // ---- Plaza ----
    ['🐾 Todas', '🐾 Totes', '🐾 All'], ['=amistad', 'amistat', 'friend'], ['=petición', 'petició', 'request'],
    ['Ahora mismo no hay más mascotas con xip en la plaza.', 'Ara mateix no hi ha més mascotes amb xip a la plaça.', 'There are no more chipped pets in the square right now.'],
    ['No hay mascotas de esa especie en la plaza.', 'No hi ha mascotes d\'aquesta espècie a la plaça.', 'There are no pets of that species in the square.'],
    ['Quitar amistad', 'Treure l\'amistat', 'Remove friendship'], ['Petición enviada: espera su respuesta.', 'Petició enviada: espera la resposta.', 'Request sent: wait for the answer.'],
    ['Te ha pedido amistad: mira arriba.', 'T\'ha demanat amistat: mira a dalt.', 'They asked to be friends: look above.'], ['🤝 Pedir amistad', '🤝 Demanar amistat', '🤝 Ask to be friends'],
    ['☕ Quedada virtual', '☕ Quedada virtual', '☕ Virtual meetup'], ['🟢 Quedada en línea', '🟢 Quedada en línia', '🟢 Online meetup'], ['🏓 Ping-pong en directo', '🏓 Ping-pong en directe', '🏓 Live ping-pong'],
    ['dos tiempos · afecto y ratos', 'dues parts · afecte i estones', 'two halves · affection and moments'], ['· dueño:', '· amo:', '· owner:'], ['· 🤝 {amigo|amiga} de {s}', '· 🤝 {amic|amiga} de {1}', '· 🤝 friends with {1}'],
    ['🔖 {s} necesita el xip para hacer vida social. Compra uno en el Súper (💊 Farmacia) y aplícalo en su 🏥 Clínica.', '🔖 {1} necessita el xip per fer vida social. Compra\'n un al Súper (💊 Farmàcia) i aplica\'l a la seva 🏥 Clínica.', '🔖 {1} needs a chip to socialise. Buy one at the Supermarket (💊 Pharmacy) and apply it at its 🏥 Clinic.'],
    ['{s} no puede ir a la plaza ahora mismo.', '{1} no pot anar a la plaça ara mateix.', '{1} can\'t go to the square right now.'],
    // ---- Súper y despensa ----
    ['🍽️ Alimentación', '🍽️ Alimentació', '🍽️ Food'], ['🧼 Limpieza', '🧼 Neteja', '🧼 Cleaning'], ['💊 Farmacia', '💊 Farmàcia', '💊 Pharmacy'], ['🧸 Juguetes', '🧸 Joguines', '🧸 Toys'], ['🎀 Accesorios', '🎀 Accessoris', '🎀 Accessories'],
    ['Pienso para gatos', 'Pinso per a gats', 'Cat food'], ['Pienso para perros', 'Pinso per a gossos', 'Dog food'], ['Heno y pienso para conejos', 'Fenc i pinso per a conills', 'Hay and pellets for rabbits'], ['Agua fresca', 'Aigua fresca', 'Fresh water'],
    ['Tableta de chocolate', 'Rajola de xocolata', 'Chocolate bar'], ['Pizza familiar', 'Pizza familiar', 'Family pizza'], ['Bandeja de uvas', 'Safata de raïm', 'Tray of grapes'], ['Arena para gatos', 'Sorra per a gats', 'Cat litter'],
    ['Bolsas y limpieza para perros', 'Bosses i neteja per a gossos', 'Bags and cleaning for dogs'], ['Lecho para conejos', 'Llit per a conills', 'Bedding for rabbits'], ['Lejía', 'Lleixiu', 'Bleach'], ['Limpiador de suelos', 'Netejador de terres', 'Floor cleaner'],
    ['Xip (microchip)', 'Xip (microxip)', 'Chip (microchip)'], ['Vacuna', 'Vacuna', 'Vaccine'], ['Licencia', 'Llicència', 'Licence'], ['{n} partidas', '{1} partides', '{1} games'], ['{n} partida', '{1} partida', '{1} game'], ['Pelota de juego (partidas)', 'Pilota de joc (partides)', 'Game ball (games)'], ['Pelota de juego', 'Pilota de joc', 'Game ball'],
    ['Collar', 'Collaret', 'Collar'], ['Jaula', 'Gàbia', 'Cage'], ['Sombrero', 'Barret', 'Hat'], ['Abrigo', 'Abric', 'Coat'], ['=gratis', 'gratis', 'free'],
    ['🧺 {n} artículos = {n} ratos', '🧺 {1} articles = {2} estones', '🧺 {1} items = {2} moments'], ['🧺 {n} artículo = {n} ratos', '🧺 {1} article = {2} estones', '🧺 {1} item = {2} moments'],
    ['🛒 Compra pagada', '🛒 Compra pagada', '🛒 Purchase paid'], ['ya está en tu despensa.', 'ja és al teu rebost.', 'it is now in your pantry.'],
    ['Está vacía. Ve al Súper a llenarla.', 'És buida. Ves al Súper a omplir-lo.', 'It is empty. Go to the Supermarket to fill it.'], ['=Dar a {s}', 'Dona a {1}', 'Give to {1}'],
    ['¿Seguro que quieres dárselo a {s}? Si no es apto, se pondrá {malo|mala}.', 'Segur que vols donar-ho a {1}? Si no és apte, es posarà {malalt|malalta}.', 'Are you sure you want to give it to {1}? If it is not suitable, it will get ill.'],
    ['🤢 {s} ha comido «{s}» y se ha puesto {malo|mala}.', '🤢 {1} ha menjat «{2}» i s\'ha posat {malalt|malalta}.', '🤢 {1} ate «{2}» and got ill.'],
    ['💰 Has cobrado {n} ratos.', '💰 Has cobrat {1} estones.', '💰 You collected {1} moments.'],
    ['¿Comprar ahora una ración de emergencia?', 'Comprar ara una ració d\'emergència?', 'Buy an emergency portion now?'],
    ['🤒 Te has pasado: {s} se ha puesto malo ({s}).', '🤒 T\'has passat: {1} s\'ha posat malalt ({2}).', '🤒 You overdid it: {1} got ill ({2}).'], ['🏥 Te has pasado otra vez: {s} ha acabado en la clínica.', '🏥 T\'has passat una altra vegada: {1} ha acabat a la clínica.', '🏥 You overdid it again: {1} ended up at the clinic.'],
    ['📧 Avisos por correo: sí', '📧 Avisos per correu: sí', '📧 Email alerts: yes'], ['📧 Avisos por correo: no', '📧 Avisos per correu: no', '📧 Email alerts: no'],
    ['🎟️ Servicios', '🎟️ Serveis', '🎟️ Services'], ['=Baño y corte', 'Bany i tall', 'Wash and cut'], ['=Día de vacaciones', 'Dia de vacances', 'Holiday day'],
    ['Tienes {n} «Baño y corte» en la despensa.', 'Tens {1} «Bany i tall» al rebost.', 'You have {1} “Wash and cut” in the pantry.'],
    ['Se compra en el 🛒 Súper (🎟️ Servicios): {n} ratos.', 'Es compra al 🛒 Súper (🎟️ Serveis): {1} estones.', 'Buy it at the 🛒 Supermarket (🎟️ Services): {1} moments.'], ['=Se compra en el 🛒 Súper (🎟️ Servicios): 1 rato.', 'Es compra al 🛒 Súper (🎟️ Serveis): 1 estona.', 'Buy it at the 🛒 Supermarket (🎟️ Services): 1 moment.'],
    ['Tienes {n} días de vacaciones en la despensa.', 'Tens {1} dies de vacances al rebost.', 'You have {1} holiday days in the pantry.'], ['Tienes {n} día de vacaciones en la despensa.', 'Tens {1} dia de vacances al rebost.', 'You have {1} holiday day in the pantry.'],
    ['Se compran en el 🛒 Súper (🎟️ Servicios): {n} ratos por día.', 'Es compren al 🛒 Súper (🎟️ Serveis): {1} estones per dia.', 'Buy them at the 🛒 Supermarket (🎟️ Services): {1} moments per day.'], ['=Se compran en el 🛒 Súper (🎟️ Servicios): 1 rato por día.', 'Es compren al 🛒 Súper (🎟️ Serveis): 1 estona per dia.', 'Buy them at the 🛒 Supermarket (🎟️ Services): 1 moment per day.'],
    ['Durante las vacaciones tu mascota no se deteriora, pero tampoco gana afecto ni ratos, y no sale de casa. Su edad y su vacuna siguen contando. Los días que no uses se quedan en la despensa.', 'Durant les vacances la teva mascota no es deteriora, però tampoc guanya afecte ni estones, i no surt de casa. La seva edat i la seva vacuna continuen comptant. Els dies que no facis servir es queden al rebost.', 'During the holiday your pet does not deteriorate, but it does not gain affection or moments either, and it stays at home. Its age and vaccine keep counting. Days you do not use stay in the pantry.'],
    ['=Peluquería', 'Perruqueria', 'Groomer'], ['=✂️ Peluquería de {s}', '✂️ Perruqueria de {1}', '✂️ {1}\'s groomer'], ['=Baño y corte', 'Bany i tall', 'Wash and cut'], ['=Qué guapa.', 'Que maca.', 'How pretty.'],
    ['Baño y corte: su afecto sube {n} puntos y durante {n} días va «Arreglada»: el afecto le baja {n} puntos menos al día.', 'Bany i tall: el seu afecte puja {1} punts i durant {2} dies va «Arreglada»: l\'afecte li baixa {3} punts menys al dia.', 'Wash and cut: its affection goes up {1} points and for {2} days it is “Groomed”: affection drops {3} points less per day.'],
    ['Cuesta {n} ratos.', 'Costa {1} estones.', 'It costs {1} moments.'], ['=Cuesta 1 rato.', 'Costa 1 estona.', 'It costs 1 moment.'],
    ['✂️ Arreglada. Puede volver en {n} días.', '✂️ Arreglada. Pot tornar en {1} dies.', '✂️ Groomed. Can come back in {1} days.'], ['=✂️ Arreglada. Puede volver en 1 día.', '✂️ Arreglada. Pot tornar en 1 dia.', '✂️ Groomed. Can come back in 1 day.'], ['=✂️ Arreglada. Ya puede volver.', '✂️ Arreglada. Ja pot tornar.', '✂️ Groomed. Can come back now.'],
    // ---- Escuela ----
    ['=🎓 Escuela de {s}', '🎓 Escola de {1}', '🎓 {1}\'s school'], ['=Sentarse', 'Seure', 'Sit'], ['=Dar la pata', 'Donar la pota', 'Shake paw'], ['=Quieto', 'Quiet', 'Stay'], ['=Ven', 'Vine', 'Come'], ['=✅ Aprendida', '✅ Apresa', '✅ Learned'], ['=Clase', 'Classe', 'Class'],
    ['Imita el gesto: mira la secuencia y repítela. Sin castigos: si hoy no sale, se prueba otro día.', 'Imita el gest: mira la seqüència i repeteix-la. Sense càstigs: si avui no surt, es prova un altre dia.', 'Copy the gesture: watch the sequence and repeat it. No punishments: if it does not work today, try another day.'],
    ['Tienes {n} «Clase de adiestramiento» en la despensa.', 'Tens {1} «Classe d\'ensinistrament» al rebost.', 'You have {1} “Training class” in the pantry.'], ['=Clase de adiestramiento', 'Classe d\'ensinistrament', 'Training class'],
    ['=🎓 ¡Diplomada!', '🎓 Diplomada!', '🎓 Graduated!'], ['=Mira bien los gestos…', 'Mira bé els gestos…', 'Watch the gestures closely…'], ['Tu turno: {n}/{n}', 'El teu torn: {1}/{2}', 'Your turn: {1}/{2}'],
    ['Quieto y Ven: da el premio cuando el marcador esté en la zona verde. Con 2 aciertos de 3, la clase está superada.', 'Quiet i Vine: dona el premi quan el marcador sigui a la zona verda. Amb 2 encerts de 3, la classe està superada.', 'Stay and Come: give the treat when the marker is in the green zone. With 2 hits out of 3, the class is passed.'],
    ['=Dale el premio cuando el marcador esté en la zona verde.', 'Dona-li el premi quan el marcador sigui a la zona verda.', 'Give the treat when the marker is in the green zone.'], ['=Intento', 'Intent', 'Try'], ['=🍖 ¡Premio!', '🍖 Premi!', '🍖 Treat!'],
    ['=Mensajes', 'Missatges', 'Messages'], ['=Conversación con', 'Conversa amb', 'Conversation with'], ['=Aún no habéis hablado: escribe el primer mensaje.', 'Encara no heu parlat: escriu el primer missatge.', 'You have not talked yet: write the first message.'], ['=Limpiar la conversación', 'Netejar la conversa', 'Clear the conversation'], ['¿Limpiar esta conversación? Solo se borra de tu pantalla; la otra mascota la sigue viendo.', 'Netejar aquesta conversa? Només s\'esborra de la teva pantalla; l\'altra mascota la continua veient.', 'Clear this conversation? It is only removed from your screen; your friend still sees it.'], ['=Emoticonos', 'Emoticones', 'Emoticons'], ['=Volver al juego', 'Tornar al joc', 'Back to the game'], ['=Entra primero en el juego para usar el chat.', 'Entra primer al joc per fer servir el xat.', 'Sign in to the game first to use the chat.'], ['=Denunciar', 'Denunciar', 'Report'], ['=Bloquear o desbloquear', 'Bloquejar o desbloquejar', 'Block or unblock'], ['=Escribe un mensaje…', 'Escriu un missatge…', 'Write a message…'], ['¿Denunciar este mensaje? Se ocultará y lo revisará la administración.', 'Denunciar aquest missatge? S\'amagarà i el revisarà l\'administració.', 'Report this message? It will be hidden and reviewed by the administration.'], ['¿Bloquear a esta mascota? No podréis escribiros hasta que la desbloquees.', 'Bloquejar aquesta mascota? No us podreu escriure fins que la desbloquegis.', 'Block this pet? You will not be able to write to each other until you unblock it.'], ['=¿Desbloquear a esta mascota?', 'Desbloquejar aquesta mascota?', 'Unblock this pet?'], ['=Silenciar charlas', 'Silenciar xats', 'Mute chats'], ['=Abrir en ventana', 'Obrir en finestra', 'Open in a window'], ['=conectada', 'connectada', 'online'], ['=nuevos', 'nous', 'new'], ['=Responder', 'Respondre', 'Reply'], ['=Escribir a', 'Escriure a', 'Write to'], ['=👋 Mensaje enviado.', '👋 Missatge enviat.', '👋 Message sent.'],
    ['=aprendió «Sentarse»', 'va aprendre «Seure»', 'learned «Sit»'], ['=aprendió «Dar la pata»', 'va aprendre «Donar la pota»', 'learned «Shake paw»'], ['=aprendió «Quieto»', 'va aprendre «Quiet»', 'learned «Stay»'], ['=aprendió «Ven»', 'va aprendre «Vine»', 'learned «Come»'], ['=se diplomó en la escuela', 'es va diplomar a l\'escola', 'graduated from school'], ['=llegó a afecto 100', 'va arribar a afecte 100', 'reached affection 100'], ['=ganó su primer ping-pong', 'va guanyar el seu primer ping-pong', 'won its first ping-pong'], ['=ha ganado 10 partidas de ping-pong', 'ha guanyat 10 partides de ping-pong', 'has won 10 ping-pong games'], ['=se puso su primer accesorio', 'es va posar el seu primer accessori', 'put on its first accessory'], ['=va con 2 accesorios a la vez', 'porta 2 accessoris alhora', 'wears 2 accessories at once'], ['=hizo su primera amistad', 'va fer la seva primera amistat', 'made its first friendship'], ['=ya tiene 5 amistades', 'ja té 5 amistats', 'now has 5 friendships'], ['=cumple 30 días en casa', 'fa 30 dies que és a casa', 'has been home for 30 days'], ['=cumple 100 días en casa', 'fa 100 dies que és a casa', 'has been home for 100 days'], ['=cumple un año en casa', 'fa un any que és a casa', 'has been home for a year'], ['=ahora mismo', 'ara mateix', 'just now'], ['=Vida social', 'Vida social', 'Social life'],
    ['hace {n} min', 'fa {1} min', '{1} min ago'], ['hace {n} h', 'fa {1} h', '{1} h ago'], ['hace {n} d', 'fa {1} d', '{1} d ago'],
    ['=Vamos más despacio: hoy no estaban atentos.', 'Anem més a poc a poc: avui no estaven atents.', 'Let\'s go slower: they were not paying attention today.'], ['=🎓 ¡Se ha diplomado!', '🎓 S\'ha diplomat!', '🎓 Graduated!'], ['=🎉 ¡Ha aprendido la orden!', '🎉 Ha après l\'ordre!', '🎉 It has learned the command!'], ['=¡Muy bien!', 'Molt bé!', 'Well done!'], ['=Hoy no ha salido: otro día.', 'Avui no ha sortit: un altre dia.', 'It did not work today: another day.'],
    // ---- Bienvenida ----
    ['=Cuidar también se juega.', 'Cuidar també es juga.', 'Caring is also a game.'],
    ['Adopta un gato, un perro o un conejo y cuídalo de verdad: comida, agua, limpieza, paseo y afecto. Si lo descuidas, enferma; si lo atiendes, te lo agradece.', 'Adopta un gat, un gos o un conill i cuida\'l de debò: menjar, aigua, neteja, passeig i afecte. Si el descuides, emmalalteix; si l\'atens, t\'ho agraeix.', 'Adopt a cat, a dog or a rabbit and look after it for real: food, water, cleaning, walks and affection. If you neglect it, it gets ill; if you care for it, it thanks you.'],
    ['=🍽️ Cada semana recibes «ratos» para comprar comida y cuidados en el Súper del juego. Nada cuesta dinero real.', '🍽️ Cada setmana reps «estones» per comprar menjar i cures al Súper del joc. Res no costa diners reals.', '🍽️ Every week you receive “moments” to buy food and care at the game\'s Supermarket. Nothing costs real money.'],
    ['=🏥 Veterinario, peluquería y escuela para que esté sana y feliz.', '🏥 Veterinari, perruqueria i escola perquè estigui sana i feliç.', '🏥 Vet, groomer and school to keep it healthy and happy.'],
    ['=👥 Conoce a otros jugadores en la plaza: amistades, quedadas y ping-pong.', '👥 Coneix altres jugadors a la plaça: amistats, quedades i ping-pong.', '👥 Meet other players in the plaza: friendships, meetups and ping-pong.'],
    ['=🏖️ Si te vas de viaje, la mandas de vacaciones.', '🏖️ Si te\'n vas de viatge, l\'envies de vacances.', '🏖️ If you go away, you send it on holiday.'],
    ['=Sin puntos ni competiciones: solo tú y tu mascota. Gratis, desde el móvil o el ordenador.', 'Sense punts ni competicions: només tu i la teva mascota. Gratis, des del mòbil o l\'ordinador.', 'No points or competitions: just you and your pet. Free, from your phone or computer.'],
    ['=📜 Ver las normas del juego', '📜 Veure les normes del joc', '📜 See the game rules'],
    // ---- Vacaciones ----
    ['=Vacaciones', 'Vacances', 'Holidays'], ['=🏖️ Vacaciones de {s}', '🏖️ Vacances de {1}', '🏖️ {1}\'s holiday'], ['=Irse de vacaciones', 'Anar de vacances', 'Go on holiday'], ['=Volver ya', 'Tornar ja', 'Come back now'], ['=Buen viaje.', 'Bon viatge.', 'Have a good trip.'], ['=De vuelta en casa.', 'De tornada a casa.', 'Back home.'],
    ['Durante las vacaciones tu mascota no se deteriora, pero tampoco gana afecto ni ratos, y no sale de casa. Su edad y su vacuna siguen contando. Se paga por adelantado y no se devuelve.', 'Durant les vacances la teva mascota no es deteriora, però tampoc guanya afecte ni estones, i no surt de casa. La seva edat i la seva vacuna continuen comptant. Es paga per avançat i no es retorna.', 'During the holiday your pet does not deteriorate, but it does not gain affection or moments either, and it stays at home. Its age and vaccine keep counting. It is paid in advance and not refunded.'],
    ['Cuesta {n} ratos por día.', 'Costa {1} estones per dia.', 'It costs {1} moments per day.'], ['Cuesta {n} rato por día.', 'Costa {1} estona per dia.', 'It costs {1} moment per day.'], ['Máximo de días: {n}.', 'Màxim de dies: {1}.', 'Maximum days: {1}.'],
    ['=Días', 'Dies', 'Days'],
    ['🏖️ De vacaciones: vuelve en {n} días. Mientras tanto no necesita nada.', '🏖️ De vacances: torna d\'aquí a {1} dies. Mentrestant no necessita res.', '🏖️ On holiday: back in {1} days. It needs nothing meanwhile.'],
    ['🏖️ De vacaciones: vuelve en {n} día. Mientras tanto no necesita nada.', '🏖️ De vacances: torna d\'aquí a {1} dia. Mentrestant no necessita res.', '🏖️ On holiday: back in {1} day. It needs nothing meanwhile.'],
    ['Está de vacaciones: vuelve en {n} días.', 'És de vacances: torna d\'aquí a {1} dies.', 'On holiday: back in {1} days.'], ['Está de vacaciones: vuelve en {n} día.', 'És de vacances: torna d\'aquí a {1} dia.', 'On holiday: back in {1} day.'],
    // ---- Clínica y accesorios ----
    ['=🏥 Clínica de {s}', '🏥 Clínica de {1}', '🏥 {1}\'s clinic'], ['Lo que pagas en el 🛒 Súper (💊 Farmacia) llega aquí y se aplica desde aquí.', 'El que pagues al 🛒 Súper (💊 Farmàcia) arriba aquí i s\'aplica des d\'aquí.', 'What you pay for at the 🛒 Supermarket (💊 Pharmacy) arrives here and is applied from here.'],
    ['=🔖 Xip', '🔖 Xip', '🔖 Chip'], ['=💉 Vacuna', '💉 Vacuna', '💉 Vaccine'], ['=📄 Licencia', '📄 Llicència', '📄 Licence'],
    ['Una vez en la vida. Con xip nunca se pierde del todo.', 'Un cop a la vida. Amb xip mai no es perd del tot.', 'Once in a lifetime. With a chip it is never fully lost.'],
    ['Vale para su etapa actual ({s}). Protege de virus y epidemias.', 'Val per a la seva etapa actual ({1}). Protegeix de virus i epidèmies.', 'Valid for its current stage ({1}). Protects against viruses and epidemics.'],
    ['Concedida.', 'Concedida.', 'Granted.'], ['Una vez en la vida. Hace falta para adoptar más mascotas.', 'Un cop a la vida. Cal per adoptar més mascotes.', 'Once in a lifetime. Needed to adopt more pets.'],
    ['Aplicar (tienes {n})', 'Aplica (en tens {1})', 'Apply (you have {1})'], ['Se compra en el Súper, 💊 Farmacia ({n} ratos)', 'Es compra al Súper, 💊 Farmàcia ({1} estones)', 'Buy it at the Supermarket, 💊 Pharmacy ({1} moments)'],
    ['=🎀 Accesorios de {s}', '🎀 Accessoris de {1}', '🎀 {1}\'s accessories'], ['frena {n} de afecto al día', 'frena {1} d\'afecte al dia', 'slows {1} affection per day'], ['No lleva ningún accesorio.', 'No porta cap accessori.', 'It is not wearing any accessory.'],
    ['no es para su especie', 'no és per a la seva espècie', 'not for its species'], ['No tienes accesorios en la despensa. Se compran en el 🛒 Súper (pasillo 🎀).', 'No tens accessoris al rebost. Es compren al 🛒 Súper (passadís 🎀).', 'You have no accessories in your pantry. Buy them at the 🛒 Supermarket (🎀 aisle).'],
    ['Lleva ({n}/{n})', 'Porta ({1}/{2})', 'Wearing ({1}/{2})'], ['En tu despensa', 'Al teu rebost', 'In your pantry'], ['💗 En total, su afecto baja {n} puntos menos al día.', '💗 En total, el seu afecte baixa {1} punts menys al dia.', '💗 In total, its affection drops {1} points less per day.'],
    // ---- Avisos, diario, ajustes ----
    ['🔔 Avisos', '🔔 Avisos', '🔔 Notifications'], ['Marcar leídos', 'Marca com a llegits', 'Mark as read'], ['No hay avisos.', 'No hi ha avisos.', 'No notifications.'], ['Aún no hay nada escrito.', 'Encara no hi ha res escrit.', 'Nothing written yet.'],
    ['Por defecto {n} · de {n} a {n}', 'Per defecte {1} · de {2} a {3}', 'Default {1} · from {2} to {3}'], ['Valor guardado.', 'Valor desat.', 'Value saved.'], ['=Hecho.', 'Fet.', 'Done.'],
    ['Reloj adelantado: {s}.', 'Rellotge avançat: {1}.', 'Clock moved forward: {1}.'], ['📨 Aviso de prueba enviado ({n}). Mira la 🔔 del otro jugador y su móvil.', '📨 Avís de prova enviat ({1}). Mira la 🔔 de l\'altre jugador i el seu mòbil.', '📨 Test notification sent ({1}). Check the other player\'s 🔔 and phone.'], ['Empezamos de cero.', 'Comencem de zero.', 'Starting over.'],
    ['Avisos quitados en este dispositivo.', 'Avisos retirats en aquest dispositiu.', 'Notifications turned off on this device.'], ['📲 Avisos activados en este dispositivo.', '📲 Avisos activats en aquest dispositiu.', '📲 Notifications turned on for this device.'],
    ['Sin permiso no podemos avisarte.', 'Sense permís no et podem avisar.', 'Without permission we can\'t notify you.'], ['Los avisos al móvil aún no están activados en el servidor.', 'Els avisos al mòbil encara no estan activats al servidor.', 'Phone notifications are not enabled on the server yet.'],
    ['No se pudo activar.', 'No s\'ha pogut activar.', 'Could not turn it on.'],
    ['Para activarlos: pulsa el candado 🔒 junto a la dirección de la web → Permisos (o Configuración del sitio) → Notificaciones → Permitir. Luego recarga la página y vuelve a pulsar aquí.', 'Per activar-los: prem el cadenat 🔒 al costat de l\'adreça web → Permisos (o Configuració del lloc) → Notificacions → Permet. Després recarrega la pàgina i torna a prémer aquí.', 'To turn them on: tap the padlock 🔒 next to the web address → Permissions (or Site settings) → Notifications → Allow. Then reload the page and tap here again.'],
    ['En iPhone los avisos solo funcionan con la app instalada: pulsa Compartir ⬆️ (abajo, en Safari) → «Añadir a pantalla de inicio» → Añadir. Abre Mascotas desde el nuevo icono, entra en el menú ☰ y pulsa «Avisos en este dispositivo». Hace falta iOS 16.4 o más.', 'A l\'iPhone els avisos només funcionen amb l\'app instal·lada: prem Comparteix ⬆️ (a baix, a Safari) → «Afegeix a la pantalla d\'inici» → Afegeix. Obre Mascotes des de la nova icona, entra al menú ☰ i prem «Avisos en aquest dispositiu». Cal iOS 16.4 o més.', 'On iPhone, notifications only work with the installed app: tap Share ⬆️ (bottom, in Safari) → «Add to Home Screen» → Add. Open Mascotas from the new icon, go to the ☰ menu and tap «Notifications on this device». Requires iOS 16.4 or later.'],
    // ---- Pelota ----
    ['🎾 ¡Lanzar!', '🎾 Llança!', '🎾 Throw!'], ['🎾 Lanza la pelota a {s}', '🎾 Llança la pilota a {1}', '🎾 Throw the ball to {1}'], ['No hemos podido validar esta partida.', 'No hem pogut validar aquesta partida.', 'We could not validate this game.'],
    ['{s} ha recogido la pelota', '{1} ha recollit la pilota', '{1} caught the ball'], ['de {n} veces. Afecto +{n}.', 'de {1} vegades. Afecte +{2}.', 'out of {1} times. Affection +{2}.'],
    ['Lanzamientos {n}/{n} · Recogidas {n}', 'Llançaments {1}/{2} · Recollides {3}', 'Throws {1}/{2} · Caught {3}'], ['¡La recoge! 🐾', 'La recull! 🐾', 'Caught it! 🐾'], ['Se le escapó', 'Se li va escapar', 'It got away'],
    ['🤗 Le encantan los mimos.', '🤗 Li encanten les carícies.', '🤗 It loves the cuddles.'], ['🎾 ¡Qué rato de juego!', '🎾 Quina estona de joc!', '🎾 What a fun time!'],
    // ---- Ping-pong ----
    ['🏓 Tiempo {n}/2', '🏓 Part {1}/2', '🏓 Half {1}/2'], ['· tiempos {n}-{n} · a {n}', '· parts {1}-{2} · a {3}', '· halves {1}-{2} · to {3}'], ['¡Saca {s}! Prepárate…', 'Serveix {1}! Prepara\'t…', '{1} serves! Get ready…'], ['Saca {s}…', 'Serveix {1}…', '{1} serves…'],
    ['Mueve el dedo (o el ratón) a izquierda y derecha.', 'Mou el dit (o el ratolí) a esquerra i dreta.', 'Move your finger (or mouse) left and right.'], ['Preparando la partida…', 'Preparant la partida…', 'Getting the game ready…'],
    ['La partida se ha cerrado: nadie jugaba.', 'La partida s\'ha tancat: ningú jugava.', 'The game was closed: nobody was playing.'], ['🤝 Empate ({n}-{n}).', '🤝 Empat ({1}-{2}).', '🤝 Draw ({1}-{2}).'],
    ['🏆 ¡Has ganado {n}-{n}!', '🏆 Has guanyat {1}-{2}!', '🏆 You won {1}-{2}!'], ['😅 Has perdido {n}-{n}.', '😅 Has perdut {1}-{2}.', '😅 You lost {1}-{2}.'], ['Se fue de la partida.', 'Se\'n va anar de la partida.', 'They left the game.'], ['Dejaste la partida.', 'Has deixat la partida.', 'You left the game.'],
    ['💗 +{n} afecto · +{n} ratos', '💗 +{1} afecte · +{2} estones', '💗 +{1} affection · +{2} moments'], ['Sin premio esta vez.', 'Sense premi aquesta vegada.', 'No prize this time.'], ['(no cuenta entre las partidas del día)', '(no compta entre les partides del dia)', '(does not count toward the day\'s games)'],
    ['Si sales ahora pierdes la partida. ¿Salir?', 'Si surts ara perds la partida. Sortir?', 'If you leave now you lose the game. Leave?'], ['¿Quitar esta amistad?', 'Treure aquesta amistat?', 'Remove this friendship?'],
    ['Fin del tiempo 1', 'Final de la part 1', 'End of half 1'], ['🏆 Es para ti', '🏆 És per a tu', '🏆 It is yours'], ['Es para {s}', 'És per a {1}', 'It goes to {1}'], ['Tiempo 2: saca {s}', 'Part 2: serveix {1}', 'Half 2: {1} serves'],
    ['🏓 Tiempo 1', '🏓 Part 1', '🏓 Half 1'], ['Saca {s}', 'Serveix {1}', '{1} serves'], ['Fin de la partida', 'Final de la partida', 'End of the game'], ['Partida cerrada', 'Partida tancada', 'Game closed'], ['🤝 Empate', '🤝 Empat', '🤝 Draw'],
    ['🏆 ¡Has ganado!', '🏆 Has guanyat!', '🏆 You won!'], ['😅 Has perdido', '😅 Has perdut', '😅 You lost'], ['Tiempos {n} - {n}', 'Parts {1} - {2}', 'Halves {1} - {2}'], ['💗 +{n} · +{n} ratos', '💗 +{1} · +{2} estones', '💗 +{1} · +{2} moments'], ['Sin premio', 'Sense premi', 'No prize'],
  ];

  const idx = lang === 'ca' ? 1 : 2;
  const exact = new Map(), anchored = [], frags = [];
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const build = (es, anchor) => {
    let src = '', n = 0;
    for (const p of es.split(/(\{[sn]\})/)) {
      if (p === '{s}') { src += '([^.!?«»:()\\n]+)'; n++; }
      else if (p === '{n}') { src += '(-?\\d+(?:[.,]\\d+)?)'; n++; }
      else src += esc(p);
    }
    if (anchor) return { re: new RegExp('^' + src + '$', 'u'), n };
    if (/\p{L}/u.test(es[0])) src = '(?<![\\p{L}\\d])' + src;
    if (/\p{L}/u.test(es[es.length - 1])) src += '(?![\\p{L}])';
    return { re: new RegExp(src, 'gu'), n };
  };
  const expand = e => (e.some(p => typeof p === 'string' && /\{[^{}|]*\|[^{}|]*\}/.test(p)) ? ['m', 'f'].map(sx => e.map(p => window.gx(p, sx))) : [e]);
  for (const e of E.flatMap(expand)) {
    let es = e[0]; const to = e[idx];
    if (to === undefined || to === es) continue;
    if (es[0] === '=') {
      es = es.slice(1);
      if (/\{[sn]\}/.test(es)) anchored.push({ ...build(es, true), to }); else exact.set(es, to);
    } else frags.push({ es, ...build(es, false), to });
  }
  frags.sort((a, b) => b.es.length - a.es.length);

  const capT = c => exact.get(c.trim()) ?? c;
  const fill = (to, caps) => to.replace(/\{(\d)\}/g, (_, k) => capT(caps[k - 1]));
  function tr(str) {
    if (typeof str !== 'string' || !/\p{L}/u.test(str)) return str;
    const t = str.trim();
    if (exact.has(t)) return str.replace(t, exact.get(t));
    for (const a of anchored) { const m = t.match(a.re); if (m) return str.replace(t, fill(a.to, m.slice(1))); }
    const outs = []; let s = str;
    for (const f of frags) {
      f.re.lastIndex = 0;
      s = s.replace(f.re, (...m) => { outs.push(fill(f.to, m.slice(1, 1 + f.n))); return '\uE000' + (outs.length - 1) + '\uE001'; });
    }
    for (let i = 0; i < 3 && s.includes('\uE000'); i++) s = s.replace(/\uE000(\d+)\uE001/g, (_, k) => outs[k]);
    return s;
  }
  window.tx = tr;
  window.w = s => exact.get(String(s).trim()) ?? s;

  const skip = n => { const p = n.parentElement; return !p || !!p.closest('[data-i18n-skip],script,style,textarea'); };
  const doText = n => { if (skip(n)) return; const v = n.data, t = tr(v); if (t !== v) n.data = t; };
  const ATTRS = ['placeholder', 'aria-label', 'title'];
  const doAttrs = el => { for (const a of ATTRS) { const v = el.getAttribute(a); if (v) { const t = tr(v); if (t !== v) el.setAttribute(a, t); } } };
  function walk(root) {
    if (root.nodeType === 3) return doText(root);
    if (root.nodeType !== 1 || root.closest('[data-i18n-skip]')) return;
    doAttrs(root);
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n; while ((n = tw.nextNode())) { if (n.nodeType === 3) doText(n); else doAttrs(n); }
  }
  const mo = new MutationObserver(recs => {
    for (const r of recs) {
      if (r.type === 'childList') r.addedNodes.forEach(walk);
      else if (r.type === 'characterData') doText(r.target);
      else if (r.type === 'attributes') doAttrs(r.target);
    }
    mo.takeRecords();
  });
  const nativeConfirm = window.confirm.bind(window);
  window.confirm = m => nativeConfirm(tr(m));
  const start = () => { walk(document.body); mo.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS }); };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
