# Nepal Police OSINT Platform — Frontend Build Spec

A hand-off document for a frontend developer. It lists every **feature**, the
**screens**, the **buttons/actions** on each screen, and the **API endpoint** each
button calls (method + what it does). Base URL is the server over **HTTPS** (e.g.
`https://<server-ip>:8000`). Real-time camera feed uses **WebSocket** (`wss://`).

> Auth model: officers log in (`/api/auth/login`) and get a **bearer token**.
> Send it as `Authorization: Bearer <token>` on protected calls. Roles:
> `admin` > `area_supervisor` > `field_officer` (controls who can do what).

---

## 0. Cross-cutting (applies to every screen)

| Element | Behavior | API |
|---|---|---|
| Top nav bar | Links to every module; shows signed-in officer + Sign Out | — |
| 🔔 Notification bell | Polls every 5s, shows unread count, dropdown list, mark-read on open | `GET /api/notifications?officer_id=`, `POST /api/notifications/read` |
| Auth guard | Redirect to `/login` if no token (for protected screens) | `GET /api/auth/me` |

---

## 1. Login  — screen `/login`
**Feature:** officer sign-in.
| Button / field | Action | API |
|---|---|---|
| Police ID + Password → **Sign in** | Authenticate, store token+officer in localStorage, redirect | `POST /api/auth/login` `{police_id, password}` → `{token, officer}` |
| Sign Out (in nav) | Clear token, go to `/login` | — |

---

## 2. Person Search / Registry  — screen `/`
**Feature:** search the citizen registry; open a person profile; face search.
| Button / field | Action | API |
|---|---|---|
| Search box → **Search** | Text search (name, father, phone, citizenship, ID) | `GET /api/search?q=` / `GET /api/people/filter?...` |
| Filter fields (name, father, phone, district, DOB, status) | Filtered search | `GET /api/people/filter` |
| Person card → **Open profile** | Show full record + photo | `GET /api/admin/get?id=`, photo: `GET /image/{id}` |
| **Search by face** (upload photo) | Find matching enrolled person | `POST /api/search/face` (multipart photo) |
| **Generate report** | AI investigation report (PDF) | `POST /api/generate-report` |
| **Relationship graph** (link) | Open `/graph` for this person | `GET /api/relationship-graph?...` |

---

## 3. CCTV — Source (publish)  — screen `/camera/source/{cam}`
**Feature:** a phone/laptop streams its camera into the system.
| Button | Action | API |
|---|---|---|
| Camera channel dropdown (cam1–4) | Pick which feed to publish to | — |
| **Start** | getUserMedia → capture frames → upload loop | `POST /api/upload_frame/{cam}` (JPEG, ~10fps) |
| **Stop** | Stop capture + camera | — |

## 4. CCTV — Live Dashboard  — screen `/camera/dashboard`
**Feature:** command view of all live feeds with face recognition.
| Element / Button | Action | API |
|---|---|---|
| Live tiles (cam1–4) | Receive frames over WebSocket; fallback to polling | `wss://…/ws/stream/{cam}` ; fallback `GET /api/stream_frame/{cam}` |
| Face boxes | 🔴 wanted/missing · 🟢 known person (name) · 🟡 unknown | (server-rendered on the frame) |
| **Start REC / Stop REC** | Record a feed to disk | `POST /api/recording/start/{cam}` / `stop/{cam}` |
| Recordings list / download | List + play saved clips | `GET /api/recordings/{cam}`, `GET /api/recordings/{cam}/{file}` |
| **Add RTSP camera** (URL) | Pull an IP camera stream | `POST /api/rtsp/start/{cam}` ; status `GET /api/rtsp/status/{cam}` |
| Camera roster mgmt | Add/configure cameras | `GET/POST /api/cameras`, `POST /api/cameras/bulk` |
| Alerts feed | Recent wanted/missing detections | `GET /api/alerts` |

---

## 5. Watchlist / Mark Wanted  (action on a person; also in mobile)
**Feature:** push a person to **wanted/missing** (approval workflow).
| Button | Action | API |
|---|---|---|
| **Mark Wanted / Missing** (+reason) | Admin/supervisor applies instantly; field officer proposes | `POST /api/action/status` `{target_id, new_status, reason}` |
| **Approve / Reject** (supervisor) | Decide a pending request | `POST /api/action/decide` ; pending: `GET /api/actions/pending` |
| My requests | Officer's own submissions | `GET /api/actions/mine` |
| Add directly to watchlist | (admin) | `POST /api/watchlist/add` |

---

## 6. Vehicle / ANPR  — screen `/vehicle`
**Feature:** read a number plate, look up owner, flag.
| Button | Action | API |
|---|---|---|
| **Scan plate** (photo) → OCR | Read plate from image | `POST /api/ocr/plate` (multipart) |
| **Lookup owner** | Registry lookup by plate | `POST /api/vehicle/lookup` `{plate…}` |
| **Flag vehicle** | Add vehicle to watch | `POST /api/vehicle/flag` |
| **Mark spotted** | Log a sighting | `POST /api/vehicle/spotted` |

## 7. Deepfake Detection  — screen `/deepfake`
| Button | Action | API |
|---|---|---|
| **Analyze image** | Real/fake score | `POST /api/deepfake/analyze` (multipart) |
| **Analyze video** | Frame-by-frame score | `POST /api/deepfake/analyze-video` (multipart) |

## 8. Relationship Graph  — screen `/graph`
| Element | Action | API |
|---|---|---|
| Graph canvas (Cytoscape) | Nodes/edges for a person/entity | `GET /api/relationship-graph?...` |

## 9. Timeline  — screen `/timeline`
| Element | Action | API |
|---|---|---|
| Event timeline | Chronological events | `GET /api/timeline` |

## 10. Telegram OSINT  — screen `/telegram`
| Button | Action | API |
|---|---|---|
| **Search** (username/phone/keyword) | Telegram leak search | `GET /api/telegram/search?q=` |

## 11. OSINT lookups (used across screens)
| Action | API |
|---|---|
| Phone intel | `GET /api/osint/phone?phone=` |
| Username intel | `GET /api/osint/username?u=` |
| Unified intel | `GET /api/intel/unified?...` |

## 12. AI Agent / Chat  — screen `/agent`
| Button | Action | API |
|---|---|---|
| **Send (instant)** | Quick answer | `POST /api/agent/instant` `{message}` |
| **Send (expert)** | Deep analysis | `POST /api/agent/expert` `{message}` |

## 13. Evidence / Chain of custody  — screen `/evidence`
| Element | Action | API |
|---|---|---|
| Chain list / stats | Blockchain-style log | `GET /api/chain`, `GET /api/chain/stats` |
| **Verify chain** | Integrity check | `GET /api/chain/verify` |

---

## 14. Org / Personnel  — screen `/org`
**Feature:** manage police officers + areas (already exists).
| Button | Action | API |
|---|---|---|
| **Add officer** | Create officer (id, pw, name, rank, role, area, supervisor) | `POST /api/org/officer` |
| **Add area** | Create an area | `POST /api/org/area` |
| **Delete** officer/area | Remove | `POST /api/org/delete` |
| Org tree / options | Render hierarchy + dropdowns | `GET /api/org/tree`, `GET /api/org/options` |

## 15. Live Units / Map  — screen `/units`
**Feature:** live officer GPS + location history/trails + dispatch.
| Button / element | Action | API |
|---|---|---|
| Map (Leaflet) + unit list | Live officer pins, refresh 4s | `GET /api/officers/locations` |
| Click officer → **trail** | Draw recent path (history) | `GET /api/officer/track/{id}?minutes=` |
| **Start sharing my location** | Phone GPS → server (watchPosition) | `POST /api/officer/location` `{officer_id,lat,lng}` |
| **Send dispatch** | Notify one officer or a whole area | `POST /api/notify` `{officer_id|area_id, title, body}` |
| **Assign officer to area** | Reassign + auto-notify | `POST /api/officer/assign` `{officer_id, area_id}` |
| **Enable push notifications** | Subscribe device for web push | `GET /api/push/key`, `POST /api/push/subscribe` |

## 16. App Updates (OTA)  — screen `/updates`  (admin only)
**Feature:** push a new mobile build; devices download it.
| Button | Action | API |
|---|---|---|
| **Upload & publish** (version, notes, .apk/.zip) | Store a new build | `POST /api/app/upload` (multipart, admin token) |
| Release history + **Download** | List builds, download | `GET /api/app/releases`, `GET /api/app/download/{file}` |
| (device) check for update | Compare installed vs latest | `GET /api/app/latest` |

## 17. Admin (data)  — screen `/admin`
| Button | Action | API |
|---|---|---|
| **Add citizen** (photo + fields; photo-only OK) | Enroll person + face; status=wanted optional | `POST /api/admin/citizen` (multipart) |
| **Edit citizen** | Update a record | `POST /api/admin/edit` |
| Search / recent | Admin search | `GET /api/admin/search?q=`, `GET /api/admin/recent` |
| **Face engine** switch (InsightFace/DeepFace) | Change recognition backend | `GET/POST /api/admin/face-engine`, `POST /api/admin/face-engine/rebuild` |

---

## 18. Mobile PWA (field officer app)  — screen `/m`  (also `/app`, `/mobile`)
**Feature:** installable phone app for officers in the field. (Already styled.)
| Button | Action | API |
|---|---|---|
| **Scan person** (camera) | Face → identify | `POST /api/search/face` |
| **Scan vehicle** (camera) | Plate → owner | `POST /api/ocr/plate` → `POST /api/vehicle/lookup` |
| **Mark wanted/missing** | Status change (perm-gated) | `POST /api/action/status` |
| Install / QR | PWA manifest / QR to install | `GET /manifest.webmanifest`, `/qr` |

---

## Real-time + system endpoints
| Purpose | API |
|---|---|
| Live frame stream (dashboard) | `WS /ws/stream/{cam}` |
| Single latest frame (poll fallback) | `GET /api/stream_frame/{cam}` |
| Server info / health | `GET /api/server-info`, `GET /api/ping`, `GET /api/stats` |
| RTMP ingest info | `GET /api/rtmp/info` |
| Push service worker | `GET /sw.js` |

---

## How to brief the dev (the short version)

1. **Screens** = the list above (`/`, `/camera/dashboard`, `/vehicle`, `/units`, …).
2. For each screen, the **"Button / Action → API"** table tells them exactly what
   to wire each control to.
3. **Auth**: every protected call needs `Authorization: Bearer <token>`; gate
   admin-only screens (`/admin`, `/updates`) on `officer.role === 'admin'`.
4. **Real-time**: the dashboard uses a WebSocket with an HTTP-poll fallback.
5. **Design system**: Inter font, navy `#0a2a5e` / red `#c8102e` / bg `#eef2f8`,
   12px radius, shared nav bar — reuse the tokens already in the CSS.
