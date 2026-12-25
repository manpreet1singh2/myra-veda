`python -m myra identity lora` writes the training set and `train.json` here once 12 verified images exist.
Then, from this folder: `mflux-train --config train.json`. Weights are not committed.

After training, unpack the adapter, add it to `identity_profile.json` and run `python -m myra identity check <photo>` on test photos before using it:
`"lora": {"path": "identity/character_lora/myra.safetensors", "scale": 0.8}`
