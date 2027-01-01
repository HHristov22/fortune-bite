# GlasLab voices

[GlasLab FastAPI](https://github.com/HHristov22/glaslab/blob/main/docs/api.md) supplies all speech. FortuneBite does not run a synthesis model. New tables offer **Lora** (the default) and **Yavor**. The full migration mapping below preserves the six historical voice IDs.

| Voice | ID | Previous group label |
|---|---|---|
| Lora | `lora` | Yana |
| Vera | `vera` | Mila |
| Siyana | `siyana` | Raya |
| Niki | `niki` | Kamen |
| Ivo | `ivo` | Boris |
| Yavor | `yavor` | Alex |

The mapping preserves references without promising the same vocal timbre. Migration 0006 and the API types define the original catalog. Before adding a voice, check `GET /v1/voices` and update the catalog, types and tests. Introduce a new fingerprint version when synthesis changes. Retain the implementation used by migration 0006.

## Samples and recordings

The worker fetches samples from `GET /v1/voices/{voice}/sample`. The current ten catalog texts have 20 MP3 recordings, one per text for each of Lora and Yavor. The previous 20-text catalog had 40. Check the [shared recording](AUDIO.md#check-both-voices) first for catalog items.

For a missing recording or custom fortune, send only the reading text, voice, speed and MP3 format to `POST /v1/speech`. Never attach participant details or attribution. Text-only mode makes no synthesis request.

The GlasLab migration preserved draws, canceled obsolete jobs and queued new recordings for prepared fortunes requiring audio. Old objects stayed inaccessible until retention cleanup. Fewer slices may be available while replacements are being prepared. Follow the [worker instructions](AUDIO.md).

## Automatic reading

Authors enter only the fortune text. With audio enabled, [speech preparation](../apps/api/domain/speech_text.py) works on an in-memory copy. It normalizes spaces, replaces square brackets with parentheses and spells out common numbers and percentages up to 100. A small dictionary selects the Bulgarian forms of one and two. For unfamiliar combinations, dates and decimals, GlasLab handles the digits. The slip and history retain the original text.

The job fingerprint includes the prepared text. The worker applies the same preparation immediately before requesting the MP3. Existing recordings remain valid under their original fingerprints. Retrying an older job uses its original reading. This requires no extra service, request or database column. Keep API and worker versions compatible.
