# Wedding sample images

Photorealistic fixtures for local testing (upload flow, vibe tags, mood board grid).

| File | Theme |
|------|-------|
| `garden-backdrop.jpg` | Outdoor ceremony / rustic garden venue |
| `wedding-cake.jpg` | Tiered cake, blush + sage florals |
| `wedding-dress.jpg` | Lace A-line dress |
| `table-vibe.jpg` | Romantic table flat lay (candles, eucalyptus) |

## Use in the app

1. Run `./init.sh` and open http://localhost:5173
2. Click **Load sample images** on the upload section

## Use manually

- **Browser:** upload via the file picker from this folder
- **CLI:**

```bash
curl -F "files=@tests/fixtures/wedding/garden-backdrop.jpg" \
     -F "files=@tests/fixtures/wedding/wedding-cake.jpg" \
     http://localhost:8000/api/uploads
```

Copies are also served at `/samples/*.jpg` from `frontend/public/samples/`.
