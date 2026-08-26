# Home Assistant voice configuration

The ESP32 device is assigned to the `Living Room` area in Home Assistant.

The custom sentence in `custom_sentences/en/s3_voice_volume.yaml` maps unqualified commands such as `set volume to 50 percent` to media players in that area.
It uses Home Assistant's native `HassSetVolume` intent, including spoken-number parsing from zero through one hundred.

Deploy the sentence file to `/config/custom_sentences/en/s3_voice_volume.yaml` on the Home Assistant host.
Run `ha core check`, then reload the Conversation integration or restart Home Assistant.
