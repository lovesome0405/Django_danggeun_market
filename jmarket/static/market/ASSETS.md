# Daangn UI learning clone — assets

This project is a learning and portfolio clone, not the official Daangn service.

- Layout reference: the seven user-provided screenshots dated 2026-10-29 and the public https://www.daangn.com/kr/ page. Reference screenshots and real marketplace content are not shipped as site assets.
- `images/carrot.svg`, `images/neighborhood.svg`, and the SVG symbols in `templates/market/icons.html` are code-drawn approximations made for this learning project. The neighborhood graphic is schematic and is not a live map or a real location.
- `fonts/PretendardVariable.woff2`: Pretendard 1.3.9 by orioncactus, licensed under the SIL Open Font License; see `fonts/OFL.txt`. This is a substitute for the reference site's font.
- Product images always come from the existing `Product.image_url` and Supabase Storage upload flow. No sample product photos, example listings, copied community posts, businesses, or car listings are installed.

CSS is split into common, home, product, auth, and chat styles. `common.js` manages only presentation controls. `chat.js` uses the existing authenticated `/ws/chat/<room_id>/` endpoint and the existing JSON protocol (`message`, `username`, `created_at`).
