# Camera Zoom / Snapshot — API contract (backend = Claude, UI = Gemini)

Server-side **digital zoom** from each camera's full-resolution frame, so admin can
zoom in sharply (for ID / evidence) from the CCTV dashboard or a CRM modal. The
backend retains the original (pre-downscale) frame per camera; the live feed + AI
overlay still run on the 640px copy, but zoom/snapshot crop from the full-res clean frame.

> Sharpness is bounded by the SOURCE resolution. Browser-phone source = ~480px.
> RTSP/RTMP pushed at 720p/1080p gives real zoom detail.

## `GET /api/zoom/{camera_id}`
Query:
- `cx`, `cy` — normalised centre of interest, 0..1 (default 0.5, 0.5)
- `zoom` — magnification 1.0 .. 12.0 (default 2.0)
- `enhance` — 1 (default) applies CLAHE + unsharp for legibility, 0 = raw crop

Returns: `image/jpeg`. Headers:
- `X-Zoom-Available: 1|0` (0 = no frame yet; a placeholder JPEG is returned)
- `X-Zoom-Meta: {"source_w","source_h","zoom","crop":{x,y,w,h},"native":bool}`
  (`crop` is the normalised region shown; `native:true` means it was down-sampled,
  i.e. genuine optical-grade detail rather than upscaling)

## Admin-managed zoom level (PTZ-style, persists)
The admin **sets and holds** a zoom level per camera; it persists (`zoom_state.json`)
and is what `/api/zoom/{cam}` renders when called with no params — so every operator's
view reflects the level the admin dialled in.

- `GET /api/camera/{cam}/zoom` → `{camera_id, zoom_state:{cx,cy,zoom,enhance}, max_zoom}` (open read)
- `POST /api/camera/{cam}/zoom` → set absolute. Body `{cx?,cy?,zoom?,enhance?}`. **Admin only** (Bearer token, `admin_panel` perm) else `403`.
- `POST /api/camera/{cam}/zoom/step` → relative nudge for **+ / − / pan** buttons. Body `{dzoom?,dx?,dy?}`. **Admin only.**

UI: give the admin a **− / level / +** control + pan arrows on each camera → call
`/zoom/step` (or `/zoom` for absolute, e.g. a slider). The live zoom view is just
`<img src="/api/zoom/{cam}">` refreshed a few times/sec — it auto-follows the saved level.

## `GET /api/snapshot/{camera_id}`
Query: `enhance` (0/1). Returns the latest full-res **clean** (no overlay) JPEG.
Headers: `X-Snapshot-Available: 1|0`, `X-Source-Size: "1920x1080"`.

## Suggested UI (dashboard tile or CRM modal)
1. Scroll / pinch over a tile → increase `zoom`; drag → move `cx,cy`. Debounce and
   request `/api/zoom/{cam}?cx=&cy=&zoom=` (~5–8 fps is plenty); swap the tile/modal
   `<img>` src or draw the returned JPEG.
2. A **Freeze & zoom** button → `GET /api/snapshot/{cam}` into a still, then zoom that
   client-side OR keep calling `/api/zoom` (server stays sharper).
3. A **Save evidence** action → download the snapshot/zoom JPEG (ties into the evidence
   chain if you POST it).
4. Show `X-Source-Size` so the operator knows the true resolution they're zooming.
