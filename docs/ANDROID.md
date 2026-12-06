# Ringtone API: ghid pentru aplicația Android

Ghidul arată cum construiești o aplicație care caută o melodie, afișează forma de undă împărțită pe secțiuni (intro, strofe, refren, outro), cu versurile, și setează bucata aleasă ca ringtone. Contractul complet e în [`API.md`](API.md).

Exemplele folosesc Kotlin, Retrofit 2, OkHttp, kotlinx.serialization, coroutines, Jetpack Compose și Media3/ExoPlayer. Pot fi adaptate și la alte biblioteci.

## 1. Fluxul ecranelor

```
[Căutare] ──POST /jobs──▶ [Procesare: progres 0–100 %] ──done──▶ [Editor]
                                    │ failed                          │
                                    ▼                                 ▼
                         mesaj din error.message        formă de undă + secțiuni colorate
                         + „Încearcă din nou”           + versuri pe secțiune
                                                        + selecție start/end (lipită de granițe)
                                                        + ▶ previzualizare (ExoPlayer pe /audio)
                                                        + [Setează ca ringtone]
                                                              │ POST /ringtone
                                                              ▼
                                                    MediaStore + RingtoneManager
```

## 2. Modelele (identice cu schema API)

```kotlin
@Serializable data class JobCreate(val query: String)

@Serializable data class ErrorBody(
    val code: String,
    val message: String,
    val details: Map<String, JsonPrimitive> = emptyMap(),
)

@Serializable data class Meta(
    val title: String,
    val artist: String? = null,
    val track: String? = null,
    val duration: Double,
    val video_id: String,
    val source_url: String,
    val thumbnail: String? = null,
)

@Serializable data class LyricLine(val start: Double, val end: Double, val text: String)

@Serializable data class Lyrics(
    val source: String,            // "ytmusic" | "lrclib" | "versuri_org" | "versmuzica" | "versuri_ro" | "youtube_subs" | "none"
    val synced: Boolean,
    val lines: List<LyricLine> = emptyList(),
    val text: String? = null,      // tot textul, un vers pe linie, linie goală între strofe
    val url: String? = null,       // pagina sursă (doar la sursele fără timpi)
    val diacritics_restored: Boolean = false, // diacritice adăugate automat: arată o notă discretă
)

@Serializable data class SongMeta(   // GET /meta
    val title: String,
    val artist: String? = null,
    val album: String? = null,
    val year: Int? = null,
    val cover_url: String? = null, // imagine publică, o descarci direct
    val source: String,            // "ytmusic" | "itunes"
)

@Serializable data class LyricsVersion( // GET /lyrics/versions
    val id: String,
    val artist: String? = null,    // cine cântă varianta asta, cum o numește sursa
    val title: String? = null,
    val same_artist: Boolean = false, // e artistul cerut
    val preview: String,           // primele 4 versuri
    val lyrics: Lyrics,            // versurile întregi: se salvează direct, fără altă cerere
)

@Serializable data class SongGuess(  // GET /parse (AI)
    val artist: String? = null,
    val title: String,
    val source: String = "ai",
    val provider: String,          // "deepseek" | "openrouter" | "opencode"
    val model: String,
)

@Serializable data class AiProvider( // GET /ai/status, pentru diagnostic
    val provider: String,
    val enabled: Boolean,
    val has_key: Boolean,
    val models: List<String>,
    val usable: Boolean,
    val reason: String? = null,    // disabled | no API key | no models | paused | no credit
)

@Serializable data class Section(
    val id: String,
    val kind: String,              // intro | verse | pre_chorus | chorus | bridge | instrumental | outro
    val index: Int,
    val label: String,             // already localized (Accept-Language)
    val start: Double,
    val end: Double,
    val source: String,            // lyrics | audio | both
    val confidence: Double,
    val line_ids: List<Int> = emptyList(),
)

@Serializable data class Job(
    val id: String,
    val status: String,            // queued | downloading | lyrics | analyzing | done | failed
    val progress: Int = 0,
    val query: String,
    val created_at: String,
    val expires_at: String,
    val error: ErrorBody? = null,
    val meta: Meta? = null,
    val lyrics: Lyrics? = null,
    val sections: List<Section> = emptyList(),
    val links: Map<String, String> = emptyMap(),
    val instrumental: Instrumental? = null,   // negativul, doar după POST /jobs/{id}/instrumental
)

@Serializable data class Instrumental(
    val status: String,            // queued | separating | done | failed
    val progress: Int = 0,
    val error: ErrorBody? = null,
)

@Serializable data class RingtoneRequest(
    val start: Double,
    val end: Double,
    val fade_in: Double = 0.5,
    val fade_out: Double = 1.0,
    val format: String = "m4a",    // m4a | mp3 | ogg
    val normalize: Boolean = true,
)

@Serializable data class Waveform(val per_second: Int, val peaks: List<Int>)
@Serializable data class ApiErrorEnvelope(val error: ErrorBody)
```

Configurează `Json { ignoreUnknownKeys = true }`. Serverul poate adăuga câmpuri noi, iar o aplicație publicată trebuie să le ignore.

## 3. Clientul

```kotlin
interface RingtoneApi {
    @POST("api/v1/jobs") suspend fun createJob(@Body body: JobCreate): Job
    @GET("api/v1/jobs/{id}") suspend fun job(@Path("id") id: String): Job
    @GET("api/v1/jobs/{id}/waveform") suspend fun waveform(@Path("id") id: String): Waveform
    @Streaming @POST("api/v1/jobs/{id}/ringtone")
    suspend fun ringtone(@Path("id") id: String, @Body body: RingtoneRequest): Response<ResponseBody>
    @DELETE("api/v1/jobs/{id}") suspend fun delete(@Path("id") id: String): Response<Unit>
}

fun buildApi(baseUrl: String, token: String, lang: String): RingtoneApi {
    val http = OkHttpClient.Builder()
        .addInterceptor { chain ->
            chain.proceed(chain.request().newBuilder()
                .header("Authorization", "Bearer $token")
                .header("Accept-Language", lang)       // "ro" or "en"
                .build())
        }
        .readTimeout(90, TimeUnit.SECONDS)             // ringtone cut can take a few seconds
        .build()
    val json = Json { ignoreUnknownKeys = true }
    return Retrofit.Builder().baseUrl(baseUrl).client(http)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build().create(RingtoneApi::class.java)
}
```

- **Tokenul și adresa serverului** le introduce utilizatorul în Setări. Tokenul se păstrează criptat (EncryptedSharedPreferences sau DataStore cu Tink), niciodată în cod sau în APK.
- **Erorile:** la un `HttpException`, citește corpul ca `ApiErrorEnvelope` și decide după `error.code`. `error.message` e gata de afișat.

## 4. Polling cu backoff

```kotlin
fun pollJob(api: RingtoneApi, id: String): Flow<Job> = flow {
    var delayMs = 1000L
    while (true) {
        val job = api.job(id)
        emit(job)
        if (job.status == "done" || job.status == "failed") break
        delay(delayMs)
        delayMs = (delayMs * 1.5).toLong().coerceAtMost(5000L)
    }
}
```

Pentru `status == "failed"`, afișezi `job.error?.message`. Dacă `code` e `INTERRUPTED` sau `DOWNLOAD_FAILED`, oferi butonul „Încearcă din nou”, care trimite din nou același `query`.

## 5. Forma de undă și secțiunile (Compose)

```kotlin
@Composable
fun WaveformWithSections(
    wf: Waveform, sections: List<Section>, duration: Double,
    selStart: Double, selEnd: Double, colorFor: (String) -> Color, // colors from your design tokens
) {
    Canvas(Modifier.fillMaxWidth().height(160.dp)) {
        val pxPerSec = size.width / duration.toFloat()
        sections.forEach { s ->                       // colored section background
            drawRect(colorFor(s.kind).copy(alpha = 0.18f),
                topLeft = Offset(s.start.toFloat() * pxPerSec, 0f),
                size = Size(((s.end - s.start).toFloat()) * pxPerSec, size.height))
        }
        val step = (wf.peaks.size / size.width).coerceAtLeast(1f)   // downsample peaks to pixels
        var x = 0f
        while (x < size.width) {
            val i0 = (x * step).toInt(); val i1 = ((x + 1) * step).toInt().coerceAtMost(wf.peaks.size)
            val p = (i0 until i1).maxOfOrNull { wf.peaks[it] } ?: 0
            val h = p / 255f * size.height
            drawLine(Color.Gray, Offset(x, (size.height - h) / 2), Offset(x, (size.height + h) / 2))
            x += 1f
        }
        drawRect(Color.Black.copy(alpha = 0.25f),     // selection
            topLeft = Offset(selStart.toFloat() * pxPerSec, 0f),
            size = Size(((selEnd - selStart).toFloat()) * pxPerSec, size.height))
    }
}
```

- **Culorile** le iei după `kind`, din tokenurile de design ale aplicației (de exemplu refren = accent, strofă = neutru), nu scrise direct în cod.
- **Etichetele** (`label`) se afișează deasupra benzilor. Pentru `source == "audio"`, cu `confidence` sub 0,5, arată „≈” lângă etichetă.
- **Versurile secțiunii** sunt `section.line_ids.map { job.lyrics!!.lines[it] }`. În timpul redării, evidențiezi rândul cu `start ≤ poziție < end`.

## 6. Selecția lipită de granițe

```kotlin
fun snap(t: Double, sections: List<Section>, thresholdSec: Double = 1.0): Double {
    val edges = sections.flatMap { listOf(it.start, it.end) }
    return edges.minByOrNull { abs(it - t) }?.takeIf { abs(it - t) <= thresholdSec } ?: t
}
```

- **Tap pe o secțiune:** selectezi `start..end` al ei, limitat la 40 s.
- **Recomandarea:** ringtone de **20–40 s**, pornit de la începutul **primului refren**: `sections.firstOrNull { it.kind == "chorus" }`. Limita serverului e `MAX_RINGTONE_SECONDS` (implicit 60 s); peste ea primești `TOO_LONG`.
- **Fade-uri:** implicit 0,5 s la intrare și 1–1,5 s la ieșire.

## 7. Previzualizarea

```kotlin
val player = ExoPlayer.Builder(ctx)
    .setMediaSourceFactory(DefaultMediaSourceFactory(
        OkHttpDataSource.Factory(okHttpWithAuth)))    // same OkHttp client (Authorization header)
    .build()
player.setMediaItem(MediaItem.Builder()
    .setUri("$baseUrl/api/v1/jobs/$id/audio")
    .setClippingConfiguration(MediaItem.ClippingConfiguration.Builder()
        .setStartPositionMs((selStart * 1000).toLong())
        .setEndPositionMs((selEnd * 1000).toLong()).build())
    .build())
player.prepare(); player.play()
```

`/audio` suportă `Range`, deci derularea nu descarcă toată piesa.

## 8. Descărcarea și setarea ca ringtone

```kotlin
suspend fun saveAsRingtone(ctx: Context, api: RingtoneApi, job: Job, req: RingtoneRequest): Uri {
    val resp = api.ringtone(job.id, req)
    if (!resp.isSuccessful) throw HttpException(resp)
    val name = (job.meta?.artist?.let { "$it - ${job.meta.track ?: job.meta.title}" } ?: job.meta?.title ?: "Ringtone")
    val values = ContentValues().apply {
        put(MediaStore.Audio.Media.DISPLAY_NAME, "$name.${req.format}")
        put(MediaStore.Audio.Media.TITLE, name)
        put(MediaStore.Audio.Media.MIME_TYPE, when (req.format) { "mp3" -> "audio/mpeg"; "ogg" -> "audio/ogg"; else -> "audio/mp4" })
        put(MediaStore.Audio.Media.RELATIVE_PATH, Environment.DIRECTORY_RINGTONES)
        put(MediaStore.Audio.Media.IS_RINGTONE, 1)
        put(MediaStore.Audio.Media.IS_PENDING, 1)
    }
    val resolver = ctx.contentResolver
    val uri = resolver.insert(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, values)!!
    resolver.openOutputStream(uri)!!.use { out -> resp.body()!!.byteStream().copyTo(out) }
    values.clear(); values.put(MediaStore.Audio.Media.IS_PENDING, 0)
    resolver.update(uri, values, null, null)
    return uri
}

fun setDefaultRingtone(activity: Activity, uri: Uri) {
    if (!Settings.System.canWrite(activity)) {          // WRITE_SETTINGS: special permission
        activity.startActivity(Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS,
            Uri.parse("package:${activity.packageName}")))
        return                                           // retry after the user grants it
    }
    RingtoneManager.setActualDefaultRingtoneUri(activity, RingtoneManager.TYPE_RINGTONE, uri)
}
```

- **Manifest:** `<uses-permission android:name="android.permission.WRITE_SETTINGS" tools:ignore="ProtectedPermissions"/>`. Pe Android 10+, `MediaStore` nu cere permisiune de stocare pentru fișierele create de aplicație.
- **Ringtone pentru un contact:** `ContactsContract.Contacts.CUSTOM_RINGTONE` (necesită `WRITE_CONTACTS`).
- **Notificare sau alarmă:** `TYPE_NOTIFICATION` / `TYPE_ALARM`, cu `IS_NOTIFICATION` / `IS_ALARM` în `MediaStore`.

## 9. Versuri pentru un fișier local (`GET /lyrics`)
Pentru melodiile care sunt deja pe telefon nu trebuie job. Ordinea recomandată:
1. **Fișierul de lângă melodie:**
   - `Melodie.lrc` (cu timpi), altfel `Melodie.txt`, cu același nume ca fișierul audio;
   - dacă există, nu mai întrebi serverul.
2. **`GET /api/v1/lyrics`:**
   - `artist` și `title` vin din etichetele fișierului (`MediaMetadataRetriever`) sau din numele lui („Artist - Titlu”);
   - `duration` e în secunde.
3. **Salvarea răspunsului lângă melodie:**
   - `synced == true` → `.lrc`, refăcut din `lines` (`[mm:ss.xx]text`);
   - altfel → `.txt` cu `text`, scris exact cum vine: un vers pe linie, cu o linie goală între strofe.
4. **`404 LYRICS_NOT_FOUND`:**
   - afișezi „Nu am găsit versurile” și butonul „Caută din nou”;
   - nu salvezi nimic.

```kotlin
suspend fun lyricsFor(artist: String?, title: String, durationSec: Double?): Lyrics? {
    val r = http.get("$base/api/v1/lyrics") {
        parameter("title", title); artist?.let { parameter("artist", it) }
        durationSec?.let { parameter("duration", it) }
    }
    return if (r.status == HttpStatusCode.NotFound) null else r.body()
}
```

Când `synced == false`, afișezi `text` exact cum vine, fără să-l reîmparți.

Diacriticele vin deja corectate de server:
- caracterele stricate sunt reparate;
- s și t cu sedilă devin ș și ț;
- cele lipsă sunt adăugate, doar unde nu există dubii.

Când `diacritics_restored == true`, poți afișa discret „diacritice adăugate automat”. Pentru fișierele `.lrc`/`.txt` vechi, scrise de alte programe, aplici local doar înlocuirea formelor cu sedilă (U+015F, U+0163, U+015E, U+0162) cu ș, ț, Ș, Ț și a lui ã (U+00E3) cu ă. Butonul „Caută din nou” aduce varianta corectată de server. Modul karaoke, adică evidențierea și derularea automată, are sens doar când `synced == true`.

## 9a. Albumul și coperta (`GET /meta`)
Pentru piesele fără tag-uri, cu aceiași parametri ca `/lyrics`. `404` `META_NOT_FOUND` înseamnă că nu se știe sigur: nu completezi nimic. Coperta (`cover_url`) o descarci direct și o păstrezi local; fișierul audio rămâne neatins.

## 9b. Negativul: piesa fără voce (`POST/GET /jobs/{id}/instrumental`)
Fluxul pentru „Creează negativ” dintr-un link YouTube sau YouTube Music:
1. `POST /jobs` cu linkul, apoi polling (secțiunea 4) până la `done`.
2. `POST /jobs/{id}/instrumental`, apoi polling pe `GET /jobs/{id}` până când `instrumental.status` devine `done` sau `failed`. Durează minute, nu secunde, așa că polling-ul se face rar: 3–5 s, cu backoff până la 15 s. Arăți progresul din `instrumental.progress`.
3. `GET /jobs/{id}/instrumental` se salvează atomic (fișier temporar, apoi redenumire) cu numele din `Content-Disposition`: `<Artist> - <Titlu> (negativ).mp3` (MP3 de la 2026-12-06; joburile mai vechi pot da încă `.m4a`). Versurile jobului (`lyrics`) se scriu lângă fișier ca `.lrc` sau `.txt`, la fel ca în secțiunea 9.

Dacă linkul a mai fost cerut, `POST /jobs` întoarce jobul existent (`200`). Dacă și negativul există deja, `POST .../instrumental` răspunde `200` și poți descărca imediat.

## 10. Bune practici
- **Ștergerea joburilor:** după salvarea ringtone-ului, poți șterge jobul (`DELETE /jobs/{id}`). Oricum expiră după 24 h.
- **Dedupe:** același link YouTube trimis din nou întoarce imediat jobul existent (`200`), cât timp nu a expirat.
- **Fără versuri:** `lyrics.source == "none"` înseamnă că secțiunile vin doar din audio. Arată „Versuri indisponibile” și etichetele cu „≈”.
- **Rețea:** în LAN folosești `http://<ip>:8790/`, ceea ce cere `usesCleartextTraffic` sau un `network_security_config` pentru acea adresă. Din afara LAN-ului folosești ruta HTTPS din Cosmos.
