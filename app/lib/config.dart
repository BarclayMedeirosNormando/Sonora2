/// Endereco do backend do Sonora (Cloud Run) que serve o audio pela rota /midia.
/// Cole aqui a mesma URL usada no app Sonora atual (AppConstants.cloudRunBaseUrl),
/// sem barra no final. Ex.: 'https://sonora-backend-xxxxx-uc.a.run.app'
const String urlBackend = 'https://sonora-backend-99445390129.us-central1.run.app';

/// De onde o audio e buscado. Sem backend configurado, tenta o link direto do
/// Drive (no navegador costuma falhar por CORS; no Android funciona).
String urlAudio(String fileId, [String? appId, bool download = false]) => urlBackend.isEmpty
    ? urlAudioDireto(fileId)
    : '$urlBackend/midia/$fileId?appId=${Uri.encodeQueryComponent(appId ?? '')}'
        '${sessaoAtual.isEmpty ? '' : '&s=${Uri.encodeQueryComponent(sessaoAtual)}'}'
        '${download ? '&dl=1' : ''}';

/// Sessao do usuario logado (preenchida pelo LoginService). Vai em ?s= nas URLs de audio.
String sessaoAtual = '';

/// Link direto do Drive (reserva, caso o backend falhe).
String urlAudioDireto(String fileId) =>
    'https://drive.google.com/uc?export=download&id=$fileId';

/// Endereco do Web App (Apps Script) que libera aparelhos e recebe o que foi ouvido,
/// o mesmo que termina em /exec. Deixe VAZIO para desligar o controle (o app abre para todos).
const String urlControle = 'https://script.google.com/macros/s/AKfycbyXh50EaxHMiVv4BqbFNcSZ0RmEztszXWt8LTZT_QJoLLKBgT62ffHmdxwEXaUEH17D/exec';

/// Versao mostrada na tela Inicio e enviada ao painel. Manter igual ao pubspec.yaml.
const String versaoApp = '0.8.1+15';

/// Radio Onda Plural (AzuraCast). Deixe urlRadioStream VAZIO para esconder a radio no app.
/// urlRadioStream: endereco do audio ao vivo, ex.: 'https://SEU-ENDERECO/listen/onda_plural/radio.mp3'
/// urlRadioNowPlaying: ex.: 'https://SEU-ENDERECO/api/nowplaying/1' (musica e programa no ar)
const String urlRadioStream = 'https://radio.tail04f4d0.ts.net/listen/ondaplural/radio.mp3';
const String urlRadioNowPlaying = 'https://radio.tail04f4d0.ts.net/api/nowplaying/1';
