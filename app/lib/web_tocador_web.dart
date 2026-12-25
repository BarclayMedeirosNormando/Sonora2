import 'dart:async';
import 'dart:js_interop';
import 'package:web/web.dart' as web;

/// Player web (iPhone/PWA): UM unico elemento <audio> reaproveitado.
/// O iOS so deixa tocar com a tela bloqueada se o elemento foi iniciado por um
/// toque do usuario; trocar o `src` do mesmo elemento mantem essa permissao.
/// Tambem registra a Media Session (controles na tela de bloqueio).
class WebTocador {
  WebTocador() {
    _a = web.HTMLAudioElement()..preload = 'auto';
    _a.setAttribute('playsinline', '');
    web.document.body?.append(_a);
    _a.onended = ((web.Event _) {
      aoTerminar?.call();
    }).toJS;
    _a.onerror = ((web.Event _) {
      aoErro?.call('erro de audio (${_a.error?.code})');
    }).toJS;
    _a.ontimeupdate = ((web.Event _) {
      _pos.add(Duration(milliseconds: (_a.currentTime * 1000).round()));
    }).toJS;
    _a.ondurationchange = ((web.Event _) => _emitirDuracao()).toJS;
    _a.onloadedmetadata = ((web.Event _) => _emitirDuracao()).toJS;
    _a.onplay = ((web.Event _) {
      _ms('playing');
      aoMudarEstado?.call();
    }).toJS;
    _a.onpause = ((web.Event _) {
      _ms('paused');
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

  void Function()? aoTerminar;
  void Function(String)? aoErro;
  void Function()? aoMudarEstado;
  void Function()? aoPlay;
  void Function()? aoPause;
  void Function()? aoProxima;
  void Function()? aoAnterior;

  bool get tocando => !_a.paused && !_a.ended;
  Duration get posicaoAtual => Duration(milliseconds: (_a.currentTime * 1000).round());
  Stream<Duration> get posicao => _pos.stream;
  Stream<Duration?> get duracao => _dur.stream;

  void _emitirDuracao() {
    final d = _a.duration;
    _dur.add((d.isNaN || d.isInfinite) ? null : Duration(milliseconds: (d * 1000).round()));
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

  Future<void> carregar(String url,
      {String titulo = '', String artista = '', String? arte, bool aoVivo = false}) async {
    _a.src = url;
    _a.load();
    _pos.add(Duration.zero);
    _dur.add(null);
    try {
      final art = <web.MediaImage>[];
      if (arte != null && arte.isNotEmpty) {
        art.add(web.MediaImage(src: arte, sizes: '512x512'));
      }
      _session?.metadata = web.MediaMetadata(web.MediaMetadataInit(
          title: titulo, artist: artista, album: 'Sonora', artwork: art.toJS));
    } catch (_) {}
    try {
      await _a.play().toDart;
    } catch (e) {
      aoErro?.call('$e');
    }
  }

  Future<void> tocar() async {
    try {
      await _a.play().toDart;
    } catch (e) {
      aoErro?.call('$e');
    }
  }

  void pausar() => _a.pause();

  void parar() {
    _a.pause();
    _a.removeAttribute('src');
    _a.load();
  }

  void ir(Duration d) {
    _a.currentTime = d.inMilliseconds / 1000.0;
  }
}
