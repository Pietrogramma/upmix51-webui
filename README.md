<p align="center">
  <img src="docs/logo.svg" alt="Upmix51 logo" width="140">
</p>

<h1 align="center">Upmix51</h1>

<p align="center"><a href="#en">English</a> · <a href="#it">Italiano</a> · <a href="#fr">Français</a> · <a href="#es">Español</a> · <a href="#de">Deutsch</a></p>

![Upmix51](docs/screenshot.jpg)

<a id="en"></a>
## 🇬🇧 English

**Turn stereo music into Dolby Digital 5.1, convert videos to H.265, create chapters, enlarge or reduce photos.** On Windows, on Linux, or on a NAS with Docker.

> **Disclaimer.** Upmix51 is an independent project, **not affiliated with Dolby Laboratories**. The software is provided "as is", without warranty: **always keep a backup of your files**. Read [LEGAL.md](LEGAL.md).

### Which one do I download?

| Your system | File | How to start |
|---|---|---|
| Windows 10/11, installer | `Upmix51-Setup-1.11.1.exe` | Double-click it and follow the steps |
| Windows 10/11, portable | `Upmix51-Portable-1.11.1.zip` | Extract the whole zip, open the folder, start `Upmix51.exe`. Nothing is installed |
| Linux, installer | `upmix51_1.11.1_amd64.deb` | Debian, Ubuntu, Mint: `sudo apt install ./upmix51_1.11.1_amd64.deb` |
| Linux, portable | `Upmix51-Linux-Portable-1.11.1.tar.xz` | Any recent 64-bit distribution: extract it and start `Upmix51` |
| NAS or server | Docker | See [Docker](#docker-en) below |

All files are in [Releases](https://github.com/Pietrogramma/upmix51-webui/releases/latest).

📘 **User guide (PDF):** [Upmix51-Guide-EN.pdf](docs/manual/Upmix51-Guide-EN.pdf)

Windows may show "Windows protected your PC", because the program does not have a paid signature: choose *More info*, then *Run anyway*. You can check the file first: every release lists the SHA-256 fingerprints.

### What it does

- **Audio 5.1** – adds a Dolby Digital 5.1 track made from the original stereo; the video is copied untouched. 30-second preview, per-channel volume, cover search.
- **Dubbed voices on the original audio (experimental)** – for films with two 5.1 tracks: keeps the dub, with the music and effects of the other track. It aligns the tracks, fixes the points where the other language would be heard, gives advice and shows a video preview. You choose which tracks to keep.
- **Video H.265** – makes videos smaller, using the graphics card when possible or the processor. Also reads the VIDEO_TS folder of an unprotected DVD.
- **Chapters** – adds or corrects chapters from a track list, a file or an online search.
- **Photos** – enlarges 2x or 4x with an artificial-intelligence model that runs on your computer, or reduces.
- Every result is checked before it is delivered. Nothing is replaced unless you say so. 5 languages, light and dark theme.

### Good to know

- Enlarging photos uses only the processor, needs about 5 GB of memory and can take several minutes.
- Graphics cards: NVIDIA, Intel and AMD on Windows; NVIDIA and Intel on Linux. If the card does not pass the test, the processor is used. AMD on Windows, and any card on Linux or in Docker, have not been tested on real hardware.
- The Linux packages are for 64-bit Intel/AMD computers. The Docker version should also build on ARM64, but this has not been tested.
- The program window on Windows needs Microsoft Edge WebView2, already present on Windows 11 and on updated Windows 10.

<a id="docker-en"></a>
### Docker

1. Download the example file: `curl -o docker-compose.yml https://raw.githubusercontent.com/Pietrogramma/upmix51-webui/main/docker-compose.example.yml`
2. Edit `docker-compose.yml`: replace every `/path/to/...` with your folders.
3. Start it: `docker compose up -d` (the first time it downloads the image).
4. Open `http://<your-server>:8765` in a browser.

The ready-made image is on [Docker Hub](https://hub.docker.com/r/pietrogramma/upmix51), for 64-bit Intel/AMD computers. **To update:** `docker compose pull`, then `docker compose up -d`. **To build it yourself** (needed on ARM64): download the whole project, follow the note in the example file and start it with `docker compose up -d --build`.

| Setting | Meaning |
|---|---|
| `ROOTS` | Folders you will see: `Name=/path`, separated by `;`. They can only be read, unless you add `:out`. |
| `PASSWORD` | Password for the page (any user name). Recommended. |
| `HOSTS` | Other names used to open the page, separated by commas, e.g. behind a reverse proxy. Home names and addresses already work. |
| `WORK` | Working folder for temporary files. Default: inside `/config`. |
| `TMDB_API_KEY` | Optional themoviedb.org key, for film posters. |

**Coming from version 1.4?** Your settings folder can stay. Library folders can no longer be unlocked from the page: to write to a folder, add `:out`. The file menu (rename, copy, move, delete) and the `THREADS` and `BACKUP_NAME` settings no longer exist; limit the processor with `cpus`. If you prefer the old version, use the tag `v1.4.3`.

**Do not expose Upmix51 to the internet.**

### Licence

Upmix51 is [MIT](LICENSE). The packages also contain FFmpeg (GPL v3), Qt on Linux (LGPL v3) and other free components: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<a id="it"></a>
## 🇮🇹 Italiano

**Trasforma la musica stereo in Dolby Digital 5.1, converte i video in H.265, crea i capitoli, ingrandisce o riduce le foto.** Su Windows, su Linux o su un NAS con Docker.

> **Avvertenza.** Upmix51 è un progetto indipendente, **non affiliato a Dolby Laboratories**. Il software è fornito «così com'è», senza garanzia: **tieni sempre una copia di backup dei tuoi file**. Leggi [LEGAL.md](LEGAL.md).

### Quale scarico?

| Il tuo sistema | File | Come si avvia |
|---|---|---|
| Windows 10/11, da installare | `Upmix51-Setup-1.11.1.exe` | Doppio clic e segui i passaggi |
| Windows 10/11, portable | `Upmix51-Portable-1.11.1.zip` | Estrai tutto lo zip, apri la cartella e avvia `Upmix51.exe`. Non si installa nulla |
| Linux, da installare | `upmix51_1.11.1_amd64.deb` | Debian, Ubuntu, Mint: `sudo apt install ./upmix51_1.11.1_amd64.deb` |
| Linux, portable | `Upmix51-Linux-Portable-1.11.1.tar.xz` | Qualsiasi distribuzione recente a 64 bit: estrai e avvia `Upmix51` |
| NAS o server | Docker | Vedi [Docker](#docker-it) qui sotto |

Tutti i file sono in [Releases](https://github.com/Pietrogramma/upmix51-webui/releases/latest).

📘 **Manuale d'uso (PDF):** [Upmix51-Manuale-IT.pdf](docs/manual/Upmix51-Manuale-IT.pdf)

Windows può mostrare «PC protetto da Windows», perché il programma non ha una firma a pagamento: scegli *Ulteriori informazioni*, poi *Esegui comunque*. Prima puoi controllare il file: ogni versione riporta le impronte SHA-256.

### Che cosa fa

- **Audio 5.1** – aggiunge una traccia Dolby Digital 5.1 ricavata dallo stereo originale; il video viene copiato com'è. Anteprima di 30 secondi, volume di ogni canale, ricerca della copertina.
- **Voci italiane sull'audio originale (sperimentale)** – per i film con due tracce 5.1: tiene il doppiaggio, con musica ed effetti dell'altra traccia. Allinea le tracce, sistema i punti in cui si sentirebbe l'altra lingua, dà un consiglio e mostra un'anteprima video. Scegli tu quali tracce tenere.
- **Video H.265** – riduce le dimensioni dei video, con la scheda video quando è possibile o con il processore. Legge anche la cartella VIDEO_TS di un DVD non protetto.
- **Capitoli** – aggiunge o corregge i capitoli da una scaletta, da un file o da una ricerca in rete.
- **Foto** – ingrandisce 2x o 4x con un modello di intelligenza artificiale che lavora sul tuo computer, oppure riduce.
- Ogni risultato viene controllato prima della consegna. Nulla viene sostituito senza il tuo sì. 5 lingue, tema chiaro e scuro.

### Da sapere

- L'ingrandimento delle foto usa solo il processore, richiede circa 5 GB di memoria e può durare diversi minuti.
- Schede video: NVIDIA, Intel e AMD su Windows; NVIDIA e Intel su Linux. Se la scheda non supera la prova si usa il processore. AMD su Windows, e qualsiasi scheda su Linux o in Docker, non sono state provate su computer veri.
- I pacchetti Linux sono per computer Intel/AMD a 64 bit. La versione Docker dovrebbe funzionare anche su ARM64, ma non è stato provato.
- Su Windows la finestra del programma richiede Microsoft Edge WebView2, già presente in Windows 11 e in Windows 10 aggiornato.

<a id="docker-it"></a>
### Docker

1. Scarica il file di esempio: `curl -o docker-compose.yml https://raw.githubusercontent.com/Pietrogramma/upmix51-webui/main/docker-compose.example.yml`
2. Modifica `docker-compose.yml`: sostituisci ogni `/path/to/...` con le tue cartelle.
3. Avvia: `docker compose up -d` (la prima volta scarica l'immagine).
4. Apri `http://<il-tuo-server>:8765` nel browser.

L'immagine pronta è su [Docker Hub](https://hub.docker.com/r/pietrogramma/upmix51), per computer Intel/AMD a 64 bit. **Per aggiornare:** `docker compose pull`, poi `docker compose up -d`. **Per costruirla da te** (necessario su ARM64): scarica tutto il progetto, segui la nota nel file di esempio e avvia con `docker compose up -d --build`.

| Impostazione | Significato |
|---|---|
| `ROOTS` | Le cartelle che vedrai: `Nome=/percorso`, separate da `;`. Si possono solo leggere, a meno che non aggiungi `:out`. |
| `PASSWORD` | Password della pagina (qualsiasi nome utente). Consigliata. |
| `HOSTS` | Altri nomi con cui apri la pagina, separati da virgole, per esempio dietro un reverse proxy. Nomi e indirizzi di casa funzionano già. |
| `WORK` | Cartella di lavoro per i file temporanei. Di norma sta dentro `/config`. |
| `TMDB_API_KEY` | Chiave facoltativa di themoviedb.org, per le locandine dei film. |

**Usi la versione 1.4?** La cartella delle impostazioni può restare. Le cartelle della libreria non si sbloccano più dalla pagina: per scrivere in una cartella aggiungi `:out`. Il menu dei file (rinomina, copia, sposta, cancella) e le impostazioni `THREADS` e `BACKUP_NAME` non ci sono più; per limitare il processore usa `cpus`. Se preferisci la vecchia versione, usa il tag `v1.4.3`.

**Non esporre Upmix51 su internet.**

### Licenza

Upmix51 è [MIT](LICENSE). I pacchetti contengono anche FFmpeg (GPL v3), Qt su Linux (LGPL v3) e altri componenti liberi: vedi [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<a id="fr"></a>
## 🇫🇷 Français

**Transforme la musique stéréo en Dolby Digital 5.1, convertit les vidéos en H.265, crée les chapitres, agrandit ou réduit les photos.** Sous Windows, sous Linux ou sur un NAS avec Docker.

> **Avertissement.** Upmix51 est un projet indépendant, **non affilié à Dolby Laboratories**. Le logiciel est fourni « tel quel », sans garantie : **gardez toujours une sauvegarde de vos fichiers**. Lisez [LEGAL.md](LEGAL.md).

### Que télécharger ?

| Votre système | Fichier | Comment démarrer |
|---|---|---|
| Windows 10/11, à installer | `Upmix51-Setup-1.11.1.exe` | Double-cliquez et suivez les étapes |
| Windows 10/11, portable | `Upmix51-Portable-1.11.1.zip` | Extrayez tout le zip, ouvrez le dossier, lancez `Upmix51.exe`. Rien n'est installé |
| Linux, à installer | `upmix51_1.11.1_amd64.deb` | Debian, Ubuntu, Mint : `sudo apt install ./upmix51_1.11.1_amd64.deb` |
| Linux, portable | `Upmix51-Linux-Portable-1.11.1.tar.xz` | Toute distribution récente 64 bits : extrayez et lancez `Upmix51` |
| NAS ou serveur | Docker | Voir [Docker](#docker-fr) ci-dessous |

Tous les fichiers sont dans [Releases](https://github.com/Pietrogramma/upmix51-webui/releases/latest).

📘 **Mode d'emploi (PDF) :** [Upmix51-Mode-d-emploi-FR.pdf](docs/manual/Upmix51-Mode-d-emploi-FR.pdf)

Windows peut afficher « Windows a protégé votre ordinateur », car le programme n'a pas de signature payante : choisissez *Informations complémentaires*, puis *Exécuter quand même*. Vous pouvez d'abord vérifier le fichier : chaque version indique les empreintes SHA-256.

### Fonctions

- **Audio 5.1** – ajoute une piste Dolby Digital 5.1 tirée de la stéréo d'origine ; la vidéo est copiée telle quelle. Aperçu de 30 secondes, volume de chaque canal, recherche de pochette.
- **Voix françaises sur l'audio original (expérimental)** – pour les films avec deux pistes 5.1 : garde le doublage, avec la musique et les effets de l'autre piste. Aligne les pistes, corrige les passages où l'autre langue s'entendrait, donne un conseil et montre un aperçu vidéo. Vous choisissez les pistes à garder.
- **Vidéo H.265** – réduit la taille des vidéos, avec la carte graphique si possible ou le processeur. Lit aussi le dossier VIDEO_TS d'un DVD non protégé.
- **Chapitres** – ajoute ou corrige les chapitres à partir d'une liste, d'un fichier ou d'une recherche en ligne.
- **Photos** – agrandit 2x ou 4x avec un modèle d'intelligence artificielle qui tourne sur votre ordinateur, ou réduit.
- Chaque résultat est vérifié avant d'être livré. Rien n'est remplacé sans votre accord. 5 langues, thème clair et sombre.

### Bon à savoir

- L'agrandissement des photos n'utilise que le processeur, demande environ 5 Go de mémoire et peut durer plusieurs minutes.
- Cartes graphiques : NVIDIA, Intel et AMD sous Windows ; NVIDIA et Intel sous Linux. Si la carte échoue au test, le processeur est utilisé. AMD sous Windows, et toute carte sous Linux ou Docker, n'ont pas été testées sur du matériel réel.
- Les paquets Linux sont pour ordinateurs Intel/AMD 64 bits. La version Docker devrait aussi fonctionner sur ARM64, mais cela n'a pas été testé.
- Sous Windows, la fenêtre du programme nécessite Microsoft Edge WebView2, déjà présent dans Windows 11 et Windows 10 à jour.

<a id="docker-fr"></a>
### Docker

1. Téléchargez le fichier d'exemple : `curl -o docker-compose.yml https://raw.githubusercontent.com/Pietrogramma/upmix51-webui/main/docker-compose.example.yml`
2. Modifiez `docker-compose.yml` : remplacez chaque `/path/to/...` par vos dossiers.
3. Démarrez : `docker compose up -d` (la première fois, l'image est téléchargée).
4. Ouvrez `http://<votre-serveur>:8765` dans un navigateur.

L'image prête à l'emploi est sur [Docker Hub](https://hub.docker.com/r/pietrogramma/upmix51), pour ordinateurs Intel/AMD 64 bits. **Pour mettre à jour :** `docker compose pull`, puis `docker compose up -d`. **Pour la construire vous-même** (nécessaire sur ARM64) : téléchargez tout le projet, suivez la note du fichier d'exemple et démarrez avec `docker compose up -d --build`.

| Réglage | Signification |
|---|---|
| `ROOTS` | Dossiers visibles : `Nom=/chemin`, séparés par `;`. Lecture seule, sauf si vous ajoutez `:out`. |
| `PASSWORD` | Mot de passe de la page (nom d'utilisateur quelconque). Recommandé. |
| `HOSTS` | Autres noms utilisés pour ouvrir la page, séparés par des virgules, par exemple derrière un proxy inverse. Les noms et adresses du réseau local fonctionnent déjà. |
| `WORK` | Dossier de travail des fichiers temporaires. Par défaut : dans `/config`. |
| `TMDB_API_KEY` | Clé themoviedb.org facultative, pour les affiches de films. |

**Vous utilisez la version 1.4 ?** Le dossier des réglages peut rester. Les dossiers de la médiathèque ne se déverrouillent plus depuis la page : pour écrire dans un dossier, ajoutez `:out`. Le menu des fichiers (renommer, copier, déplacer, supprimer) et les réglages `THREADS` et `BACKUP_NAME` n'existent plus ; limitez le processeur avec `cpus`. Pour garder l'ancienne version, utilisez le tag `v1.4.3`.

**N'exposez pas Upmix51 sur internet.**

### Licence

Upmix51 est sous licence [MIT](LICENSE). Les paquets contiennent aussi FFmpeg (GPL v3), Qt sous Linux (LGPL v3) et d'autres composants libres : voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<a id="es"></a>
## 🇪🇸 Español

**Convierte la música estéreo en Dolby Digital 5.1, los vídeos en H.265, crea capítulos y amplía o reduce fotos.** En Windows, en Linux o en un NAS con Docker.

> **Aviso.** Upmix51 es un proyecto independiente, **no afiliado a Dolby Laboratories**. El software se ofrece «tal cual», sin garantía: **guarda siempre una copia de seguridad de tus archivos**. Lee [LEGAL.md](LEGAL.md).

### ¿Cuál descargo?

| Tu sistema | Archivo | Cómo se inicia |
|---|---|---|
| Windows 10/11, instalable | `Upmix51-Setup-1.11.1.exe` | Doble clic y sigue los pasos |
| Windows 10/11, portable | `Upmix51-Portable-1.11.1.zip` | Extrae todo el zip, abre la carpeta e inicia `Upmix51.exe`. No se instala nada |
| Linux, instalable | `upmix51_1.11.1_amd64.deb` | Debian, Ubuntu, Mint: `sudo apt install ./upmix51_1.11.1_amd64.deb` |
| Linux, portable | `Upmix51-Linux-Portable-1.11.1.tar.xz` | Cualquier distribución reciente de 64 bits: extrae e inicia `Upmix51` |
| NAS o servidor | Docker | Ver [Docker](#docker-es) más abajo |

Todos los archivos están en [Releases](https://github.com/Pietrogramma/upmix51-webui/releases/latest).

📘 **Manual de uso (PDF):** [Upmix51-Manual-ES.pdf](docs/manual/Upmix51-Manual-ES.pdf)

Windows puede mostrar «Windows protegió su PC», porque el programa no tiene una firma de pago: elige *Más información* y luego *Ejecutar de todas formas*. Antes puedes comprobar el archivo: cada versión incluye las huellas SHA-256.

### Qué hace

- **Audio 5.1** – añade una pista Dolby Digital 5.1 creada a partir del estéreo original; el vídeo se copia tal cual. Vista previa de 30 segundos, volumen de cada canal, búsqueda de carátulas.
- **Voces en español sobre el audio original (experimental)** – para películas con dos pistas 5.1: conserva el doblaje, con la música y los efectos de la otra pista. Alinea las pistas, arregla los puntos donde se oiría el otro idioma, da un consejo y muestra una vista previa en vídeo. Tú eliges qué pistas conservar.
- **Vídeo H.265** – reduce el tamaño de los vídeos, con la tarjeta gráfica si es posible o con el procesador. También lee la carpeta VIDEO_TS de un DVD sin protección.
- **Capítulos** – añade o corrige capítulos a partir de una lista, un archivo o una búsqueda en línea.
- **Fotos** – amplía 2x o 4x con un modelo de inteligencia artificial que funciona en tu ordenador, o reduce.
- Cada resultado se comprueba antes de entregarlo. Nada se sustituye sin tu permiso. 5 idiomas, tema claro y oscuro.

### Conviene saber

- La ampliación de fotos usa solo el procesador, necesita unos 5 GB de memoria y puede tardar varios minutos.
- Tarjetas gráficas: NVIDIA, Intel y AMD en Windows; NVIDIA e Intel en Linux. Si la tarjeta no supera la prueba se usa el procesador. AMD en Windows, y cualquier tarjeta en Linux o Docker, no se han probado en equipos reales.
- Los paquetes de Linux son para ordenadores Intel/AMD de 64 bits. La versión Docker debería funcionar también en ARM64, pero no se ha probado.
- En Windows la ventana del programa necesita Microsoft Edge WebView2, ya presente en Windows 11 y en Windows 10 actualizado.

<a id="docker-es"></a>
### Docker

1. Descarga el archivo de ejemplo: `curl -o docker-compose.yml https://raw.githubusercontent.com/Pietrogramma/upmix51-webui/main/docker-compose.example.yml`
2. Edita `docker-compose.yml`: sustituye cada `/path/to/...` por tus carpetas.
3. Inicia: `docker compose up -d` (la primera vez descarga la imagen).
4. Abre `http://<tu-servidor>:8765` en el navegador.

La imagen ya preparada está en [Docker Hub](https://hub.docker.com/r/pietrogramma/upmix51), para ordenadores Intel/AMD de 64 bits. **Para actualizar:** `docker compose pull`, luego `docker compose up -d`. **Para construirla tú mismo** (necesario en ARM64): descarga todo el proyecto, sigue la nota del archivo de ejemplo e inicia con `docker compose up -d --build`.

| Ajuste | Significado |
|---|---|
| `ROOTS` | Carpetas que verás: `Nombre=/ruta`, separadas por `;`. Solo se pueden leer, salvo que añadas `:out`. |
| `PASSWORD` | Contraseña de la página (cualquier usuario). Recomendada. |
| `HOSTS` | Otros nombres con los que abres la página, separados por comas, por ejemplo tras un proxy inverso. Los nombres y direcciones de casa ya funcionan. |
| `WORK` | Carpeta de trabajo para archivos temporales. Por defecto, dentro de `/config`. |
| `TMDB_API_KEY` | Clave opcional de themoviedb.org, para carteles de películas. |

**¿Usas la versión 1.4?** La carpeta de ajustes puede quedarse. Las carpetas de la biblioteca ya no se desbloquean desde la página: para escribir en una carpeta añade `:out`. El menú de archivos (renombrar, copiar, mover, borrar) y los ajustes `THREADS` y `BACKUP_NAME` ya no existen; limita el procesador con `cpus`. Si prefieres la versión antigua, usa la etiqueta `v1.4.3`.

**No expongas Upmix51 a internet.**

### Licencia

Upmix51 es [MIT](LICENSE). Los paquetes incluyen también FFmpeg (GPL v3), Qt en Linux (LGPL v3) y otros componentes libres: ver [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

<a id="de"></a>
## 🇩🇪 Deutsch

**Macht aus Stereomusik Dolby Digital 5.1, wandelt Videos in H.265 um, erstellt Kapitel, vergrößert oder verkleinert Fotos.** Unter Windows, unter Linux oder auf einem NAS mit Docker.

> **Hinweis.** Upmix51 ist ein unabhängiges Projekt, **nicht mit Dolby Laboratories verbunden**. Die Software wird ohne Mängelgewähr und ohne Garantie bereitgestellt: **Halte immer eine Sicherungskopie deiner Dateien bereit**. Lies [LEGAL.md](LEGAL.md).

### Welche Datei brauche ich?

| Dein System | Datei | So startest du |
|---|---|---|
| Windows 10/11, Installer | `Upmix51-Setup-1.11.1.exe` | Doppelklick und den Schritten folgen |
| Windows 10/11, portabel | `Upmix51-Portable-1.11.1.zip` | Das ganze Zip entpacken, Ordner öffnen, `Upmix51.exe` starten. Es wird nichts installiert |
| Linux, Installationspaket | `upmix51_1.11.1_amd64.deb` | Debian, Ubuntu, Mint: `sudo apt install ./upmix51_1.11.1_amd64.deb` |
| Linux, portabel | `Upmix51-Linux-Portable-1.11.1.tar.xz` | Jede aktuelle 64-Bit-Distribution: entpacken und `Upmix51` starten |
| NAS oder Server | Docker | Siehe [Docker](#docker-de) unten |

Alle Dateien findest du unter [Releases](https://github.com/Pietrogramma/upmix51-webui/releases/latest).

📘 **Bedienungsanleitung (PDF):** [Upmix51-Anleitung-DE.pdf](docs/manual/Upmix51-Anleitung-DE.pdf)

Windows zeigt eventuell „Der Computer wurde durch Windows geschützt“, weil das Programm keine kostenpflichtige Signatur hat: Wähle *Weitere Informationen* und dann *Trotzdem ausführen*. Vorher kannst du die Datei prüfen: Jede Version nennt die SHA-256-Prüfsummen.

### Funktionen

- **Audio 5.1** – fügt eine Dolby-Digital-5.1-Spur aus dem originalen Stereoton hinzu; das Video wird unverändert kopiert. 30-Sekunden-Vorschau, Lautstärke je Kanal, Coversuche.
- **Deutsche Stimmen auf dem Originalton (experimentell)** – für Filme mit zwei 5.1-Spuren: behält die Synchronisation, mit Musik und Effekten der anderen Spur. Gleicht die Spuren ab, behebt Stellen, an denen die andere Sprache zu hören wäre, gibt eine Empfehlung und zeigt eine Videovorschau. Du wählst, welche Spuren bleiben.
- **Video H.265** – verkleinert Videos, wenn möglich mit der Grafikkarte, sonst mit dem Prozessor. Liest auch den VIDEO_TS-Ordner einer ungeschützten DVD.
- **Kapitel** – ergänzt oder korrigiert Kapitel aus einer Titelliste, einer Datei oder einer Onlinesuche.
- **Fotos** – vergrößert 2x oder 4x mit einem KI-Modell, das auf deinem Computer läuft, oder verkleinert.
- Jedes Ergebnis wird vor der Übergabe geprüft. Ohne dein Ja wird nichts ersetzt. 5 Sprachen, helles und dunkles Design.

### Gut zu wissen

- Das Vergrößern von Fotos nutzt nur den Prozessor, braucht etwa 5 GB Speicher und kann mehrere Minuten dauern.
- Grafikkarten: NVIDIA, Intel und AMD unter Windows; NVIDIA und Intel unter Linux. Besteht die Karte den Test nicht, wird der Prozessor verwendet. AMD unter Windows sowie alle Karten unter Linux oder Docker wurden nicht auf echter Hardware getestet.
- Die Linux-Pakete sind für 64-Bit-Computer mit Intel/AMD. Die Docker-Version sollte auch auf ARM64 laufen, das wurde aber nicht getestet.
- Unter Windows benötigt das Programmfenster Microsoft Edge WebView2, das in Windows 11 und aktuellem Windows 10 enthalten ist.

<a id="docker-de"></a>
### Docker

1. Beispieldatei herunterladen: `curl -o docker-compose.yml https://raw.githubusercontent.com/Pietrogramma/upmix51-webui/main/docker-compose.example.yml`
2. In `docker-compose.yml`: jedes `/path/to/...` durch deine Ordner ersetzen.
3. Starten: `docker compose up -d` (beim ersten Mal wird das Image heruntergeladen).
4. `http://<dein-server>:8765` im Browser öffnen.

Das fertige Image liegt auf [Docker Hub](https://hub.docker.com/r/pietrogramma/upmix51), für 64-Bit-Computer mit Intel/AMD. **Aktualisieren:** `docker compose pull`, dann `docker compose up -d`. **Selbst bauen** (auf ARM64 nötig): das ganze Projekt herunterladen, dem Hinweis in der Beispieldatei folgen und mit `docker compose up -d --build` starten.

| Einstellung | Bedeutung |
|---|---|
| `ROOTS` | Sichtbare Ordner: `Name=/pfad`, getrennt durch `;`. Nur lesbar, außer du fügst `:out` hinzu. |
| `PASSWORD` | Passwort der Seite (beliebiger Benutzername). Empfohlen. |
| `HOSTS` | Weitere Namen, unter denen du die Seite öffnest, durch Kommas getrennt, z. B. hinter einem Reverse Proxy. Namen und Adressen im Heimnetz funktionieren bereits. |
| `WORK` | Arbeitsordner für temporäre Dateien. Standard: in `/config`. |
| `TMDB_API_KEY` | Optionaler themoviedb.org-Schlüssel für Filmplakate. |

**Du nutzt Version 1.4?** Der Einstellungsordner kann bleiben. Bibliotheksordner lassen sich nicht mehr auf der Seite entsperren: Zum Schreiben in einen Ordner `:out` hinzufügen. Das Dateimenü (umbenennen, kopieren, verschieben, löschen) sowie `THREADS` und `BACKUP_NAME` gibt es nicht mehr; begrenze den Prozessor mit `cpus`. Für die alte Version nutze das Tag `v1.4.3`.

**Mache Upmix51 nicht aus dem Internet erreichbar.**

### Lizenz

Upmix51 steht unter [MIT](LICENSE). Die Pakete enthalten auch FFmpeg (GPL v3), Qt unter Linux (LGPL v3) und weitere freie Komponenten: siehe [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
