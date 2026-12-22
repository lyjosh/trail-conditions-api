# Hiking companion development plan

The five sessions each have ten ordered commit targets. Complete only the active session. Record observed test results, real commit hashes and blockers in the session report. Keep the existing API and its Git history.

| Session | Planned commits in order |
| --- | --- |
| 1 · Foundation | 01 Architecture · 02 Local stack · 03 Composition · 04 Account schema · 05 Registration · 06 Login and sessions · 07 Account access · 08 Browser and rate-limit controls · 09 Recovery and verification · 10 Tests and handoff |
| 2 · Geospatial | 11 Spatial schema · 12 Import framework · 13 GIS and GPX · 14 OSM · 15 Route assembly · 16 Elevation sampling · 17 Verified starter data · 18 Text search · 19 Viewport and route APIs · 20 Tests and handoff |
| 3 · Frontend | 21 React setup · 22 Layout · 23 API client · 24 Account UI · 25 Explore filters · 26 Basemap · 27 Terrain · 28 Markers and routes · 29 Trail details · 30 Elevation UI and handoff |
| 4 · Planning | 31 Trip schema · 32 Trip CRUD · 33 Checklists · 34 Conditions integration · 35 Date-aware warnings · 36 Dashboard · 37 Planner · 38 Packing UI · 39 Forecast and warning UI · 40 End-to-end validation and handoff |
| 5 · Release | 41 Accessibility · 42 Performance · 43 Security · 44 Provider resilience · 45 Observability · 46 Production builds · 47 CI · 48 AWS documentation · 49 Release regression · 50 Final documentation and handoff |

Session 2 depends on a healthy local PostGIS stack. Session 3 needs stable spatial contracts and configured map sources. Session 4 depends on session identity and canonical trail slugs. Session 5 verifies the assembled application. Later session reports are created when those sessions run.
