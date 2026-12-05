from app.voices import edge_voices, elevenlabs_models, elevenlabs_voices


def test_edge_catalog_keeps_supported_languages_and_normalizes_fields():
    result = edge_voices([
        {"ShortName":"bn-BD-NabanitaNeural", "Locale":"bn-BD", "Gender":"Female"},
        {"ShortName":"en-GB-RyanNeural", "Locale":"en-GB", "Gender":"Male"},
        {"ShortName":"fr-FR-HenriNeural", "Locale":"fr-FR", "Gender":"Male"},
        {"ShortName":"broken"},
    ])
    assert [voice["voice_id"] for voice in result] == ["bn-BD-NabanitaNeural", "en-GB-RyanNeural"]
    assert result[0]["languages"] == ["bn"]
    assert result[1]["languages"] == ["en"]


def test_elevenlabs_voice_language_data_and_missing_fields_are_distinct():
    result = elevenlabs_voices([
        {"voice_id":"known", "name":"Known", "labels":{"gender":"female"},
         "verified_languages":[{"language_id":"bn", "model_id":"eleven_v3"}]},
        {"voice_id":"no-metadata", "name":"No metadata"},
        {"voice_id":"unknown-shape", "name":"Unknown shape", "verified_languages":[{}]},
        {"voice_id":"unsupported", "name":"Unsupported", "verified_languages":[{"language_id":"fr"}]},
    ])
    assert result[0]["languages"] == ["bn"]
    assert result[0]["models"] == ["eleven_v3"]
    assert result[1]["languages"] == ["multilingual"]
    assert result[2]["languages"] is None
    assert result[3]["languages"] == []


def test_elevenlabs_models_preserve_unknown_language_support():
    result = elevenlabs_models([
        {"model_id":"known", "can_do_text_to_speech":True,
         "languages":[{"language_id":"en", "name":"English"}]},
        {"model_id":"unknown"},
    ])
    assert result[0]["languages"] == ["en"]
    assert result[0]["can_do_text_to_speech"] is True
    assert result[1]["languages"] is None
    assert result[1]["can_do_text_to_speech"] is None
