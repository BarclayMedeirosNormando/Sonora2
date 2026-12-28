import 'dart:async';
import 'dart:js_interop';
import 'package:web/web.dart' as web;

/// Player web (iPhone/PWA): UM unico elemento <audio> reaproveitado.
/// O iOS so deixa tocar com a tela bloqueada se o elemento foi iniciado por um
/// toque do usuario; trocar o `src` do mesmo elemento mantem essa permissao.
/// Tambem registra a Media Session (controles na tela de bloqueio) e deixa a
/// proxima faixa ja baixada na memoria, para nao haver pausa entre as musicas.
class WebTocador {
  WebTocador() {
    _a = web.HTMLAudioElement()..preload = 'auto';
    _a.setAttribute('playsinline', '');
    web.document.body?.append(_a);
    _a.onended = ((web.Event _) {
      aoTerminar?.call();
    }).toJS;
    _a.onerror = ((web.Event _) {
      if (_a.getAttribute('src') == null) return; // parar() solta o endereco
      _falhou('erro de audio (${_a.error?.code})');
    }).toJS;
    _a.ontimeupdate = ((web.Event _) => _emitirPosicao(posicaoAtual)).toJS;
    _a.ondurationchange = ((web.Event _) => _emitirDuracao()).toJS;
    _a.onloadedmetadata = ((web.Event _) => _emitirDuracao()).toJS;
    _a.onwaiting = ((web.Event _) => _mudarCarregando(true)).toJS;
    _a.onplaying = ((web.Event _) => _mudarCarregando(false)).toJS;
    _a.onplay = ((web.Event _) {
      _ms('playing');
      aoMudarEstado?.call();
    }).toJS;
    _a.onpause = ((web.Event _) {
      _ms('paused');
      _carregando = false;
      aoMudarEstado?.call();
    }).toJS;
    _acao('play', () {
      tocar();
      aoPlay?.call();
    });
    _acao('pause', () {
      pausar();
      aoPause?.call();
    });
    _acao('nexttrack', () => aoProxima?.call());
    _acao('previoustrack', () => aoAnterior?.call());
  }

  late final web.HTMLAudioElement _a;
  final _pos = StreamController<Duration>.broadcast();
  final _dur = StreamController<Duration?>.broadcast();
  Duration _ultimaPos = Duration.zero;
  Duration? _ultimaDur;
  bool _carregando = false;
  int _carga = 0; // muda a cada faixa: respostas atrasadas da anterior sao ignoradas
  int _cargaComErro = -1;

  // Proxima faixa ja baixada (blob:), ver preparar().
  String? _prepId;
  String? _prepUrl;
  web.AbortController? _prepBusca;
  String? _blobEmUso;

  void Function()? aoTerminar;
  void Function(String)? aoErro;
  void Function()? aoMudarEstado;
  void Function()? aoPlay;
  void Function()? aoPause;
  void Function()? aoProxima;
  void Function()? aoAnterior;

  bool get tocando => !_a.paused && !_a.ended;
  bool get carregando => _carregando;
  Duration get posicaoAtual => Duration(milliseconds: (_a.currentTime * 1000).round());
  Duration? get duracaoAtual => _ultimaDur;

  // Quem comeca a ouvir recebe logo o ultimo valor (ex.: abrir o player no meio da musica).
  Stream<Duration> get posicao => _comUltimo(_pos.stream, () => _ultimaPos);
  Stream<Duration?> get duracao => _comUltimo(_dur.stream, () => _ultimaDur);

  static Stream<T> _comUltimo<T>(Stream<T> s, T Function() ultimo) =>
      Stream<T>.multi((c) {
        c.add(ultimo());
        final sub = s.listen(c.add);
        c.onCancel = sub.cancel;
      }, isBroadcast: true);

  void _emitirPosicao(Duration d) => _pos.add(_ultimaPos = d);

  void _emitirDuracao() {
    final d = _a.duration;
    _dur.add(_ultimaDur =
        (d.isNaN || d.isInfinite) ? null : Duration(milliseconds: (d * 1000).round()));
  }

  void _mudarCarregando(bool v) {
    if (_carregando == v) return;
    _carregando = v;
    aoMudarEstado?.call();
  }

  /// Avisa o erro uma vez so por faixa (o navegador avisa no elemento e no play()).
  void _falhou(String e) {
    if (_cargaComErro == _carga) return;
    _cargaComErro = _carga;
    _carregando = false;
    aoErro?.call(e);
  }

  web.MediaSession? get _session {
    try {
      return web.window.navigator.mediaSession;
    } catch (_) {
      return null;
    }
  }

  void _ms(String estado) {
    try {
      _session?.playbackState = estado;
    } catch (_) {}
  }

  void _acao(String nome, void Function() f) {
    try {
      _session?.setActionHandler(nome, ((JSAny? _) => f()).toJS);
    } catch (_) {}
  }

  Future<void> _play() async {
    final carga = _carga;
    try {
      await _a.play().toDart;
    } catch (e) {
      if (carga != _carga) return; // ja trocou de faixa: o aviso e da anterior
      final t = '$e';
      if (t.contains('AbortError')) return; // pausou/trocou antes de comecar
      if (t.contains('NotAllowedError')) {
        // o navegador exige um toque: fica pausado, sem pular a musica
        _carregando = false;
        aoMudarEstado?.call();
        return;
      }
      _falhou(t);
    }
  }

  Future<void> carregar(String url,
      {String titulo = '', String artista = '', String? arte, bool aoVivo = false}) async {
    _carga++;
    _carregando = true;
    final antigo = _blobEmUso;
    _blobEmUso = url == _prepUrl ? url : null;
    if (_blobEmUso != null) {
      _prepId = null;
      _prepUrl = null;
    }
    _a.src = url;
    _a.load();
    if (antigo != null) web.URL.revokeObjectURL(antigo);
    _emitirPosicao(Duration.zero);
    _dur.add(_ultimaDur = null);
    try {
      final art = <web.MediaImage>[];
      if (arte != null && arte.isNotEmpty) {
        art.add(web.MediaImage(src: arte, sizes: '512x512'));
      }
      _session?.metadata = web.MediaMetadata(web.MediaMetadataInit(
          title: titulo, artist: artista, album: 'Sonora', artwork: art.toJS));
    } catch (_) {}
    await _play();
  }

  /// Baixa a proxima faixa para a memoria. Se falhar, ela toca direto da internet como antes.
  Future<void> preparar(String id, String url) async {
    if (_prepId == id) return;
    descartarPreparada();
    _prepId = id;
    final busca = _prepBusca = web.AbortController();
    try {
      final r = await web.window
          .fetch(url.toJS, web.RequestInit(signal: busca.signal))
          .toDart;
      if (!r.ok || (r.headers.get('content-type') ?? '').contains('text/html')) return;
      final dados = await r.blob().toDart;
      if (_prepId != id || dados.size == 0) return;
      final som = web.Blob(<JSAny>[dados].toJS, web.BlobPropertyBag(type: 'audio/mpeg'));
      _prepUrl = web.URL.createObjectURL(som);
    } catch (_) {
      // sem internet ou cancelado
    } finally {
      if (_prepBusca == busca) _prepBusca = null;
    }
  }

  /// Endereco da faixa [id] se ela ja estiver pronta; senao cancela o que estava preparando.
  String? preparada(String id) {
    if (_prepId == id && _prepUrl != null) return _prepUrl;
    descartarPreparada();
    return null;
  }

  void descartarPreparada() {
    try {
      _prepBusca?.abort();
    } catch (_) {}
    _prepBusca = null;
    final u = _prepUrl;
    if (u != null) web.URL.revokeObjectURL(u);
    _prepUrl = null;
    _prepId = null;
  }

  Future<void> tocar() => _play();

  void pausar() => _a.pause();

  void parar() {
    _carga++;
    _carregando = false;
    descartarPreparada();
    _a.pause();
    _a.removeAttribute('src');
    _a.load();
    final u = _blobEmUso;
    if (u != null) web.URL.revokeObjectURL(u);
    _blobEmUso = null;
  }

  void ir(Duration d) {
    _a.currentTime = d.inMilliseconds / 1000.0;
    _emitirPosicao(d);
  }
}
