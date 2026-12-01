# Mitgelieferte Fremd-Dateien

Damit die App ohne Internet läuft und beim Öffnen keine Anfragen an fremde Server schickt, liegen diese
Dateien unverändert in der App (heruntergeladen am 23.11.2026).

| Datei | Projekt, Version | Quelle | Lizenz |
|---|---|---|---|
| `vendor/chart.umd.min.js` | Chart.js 4.4.1 | npm über jsDelivr: `https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js` | MIT (© Chart.js Contributors, Hinweis im Dateikopf) |
| `vendor/chartjs-plugin-annotation.min.js` | chartjs-plugin-annotation 3.0.1 | npm über jsDelivr: `https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.0.1/dist/chartjs-plugin-annotation.min.js` | MIT (© chartjs-plugin-annotation Contributors, Hinweis im Dateikopf) |
| `fonts/inter-tight-*.woff2` | Inter Tight (Gewichte 300, 400; latin, latin-ext) aus `@fontsource/inter-tight` 5.3.0 | npm über jsDelivr: `https://cdn.jsdelivr.net/npm/@fontsource/inter-tight@5.3.0/files/` | SIL Open Font License 1.1, Text in `fonts/OFL-Inter-Tight.txt` (© The Inter Project Authors) |
| `fonts/ibm-plex-mono-*.woff2` | IBM Plex Mono (Gewichte 400, 500; latin, latin-ext) aus `@fontsource/ibm-plex-mono` 5.3.0 | npm über jsDelivr: `https://cdn.jsdelivr.net/npm/@fontsource/ibm-plex-mono@5.3.0/files/` | SIL Open Font License 1.1, Text in `fonts/OFL-IBM-Plex-Mono.txt` (© IBM Corp.) |

`fonts/fonts.css` ist selbst geschrieben (nach dem Vorbild der Fontsource-CSS, nur die genutzten Gewichte).

SHA-256 zur Kontrolle:

```
d2af8974e95271638772e9e9524db5b9a6f58d6ec2d5d781400447b4a31c681e  vendor/chart.umd.min.js
f010c3c42842c98381f34ffa5613a99abeea2391080f20cfcf1b1678f3c555fa  vendor/chartjs-plugin-annotation.min.js
08949f728dc52d528e69b1667d15c89a5686a4ee9a296ff90983985f99c380f7  fonts/ibm-plex-mono-latin-400-normal.woff2
01d285447409c8a588692162439a038b8cbd7871309ee20267b0d2d91c6e8e22  fonts/ibm-plex-mono-latin-500-normal.woff2
6bc0f226a5b7884a8170e3f62c63d7675609d4631bdc5931b5cdab81821f00eb  fonts/ibm-plex-mono-latin-ext-400-normal.woff2
6bb06407c97584b0867a959e05e8874693bfeb8c317de190811c51598f2d99ea  fonts/ibm-plex-mono-latin-ext-500-normal.woff2
e21cecec3a6775da6800fb4d5700809500f1b6cdb63e36b8a83e37b579c7ae88  fonts/inter-tight-latin-300-normal.woff2
6f32da94d4f26e98cb6ccd97034d306aa38945322c816f54a93c7d15dc0905b8  fonts/inter-tight-latin-400-normal.woff2
916411165b8e21312096e88ba55e37ca1c94adbc53e224c3266126586200c8d1  fonts/inter-tight-latin-ext-300-normal.woff2
947ebce4da81e210b247cdc5eb7ab968eaa6bd12ad2ace2f21681e3756415f34  fonts/inter-tight-latin-ext-400-normal.woff2
```
