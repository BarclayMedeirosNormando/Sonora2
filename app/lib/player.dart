import 'dart:async';
import 'dart:convert';
import 'dart:math';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:just_audio/just_audio.dart';
import 'package:just_audio_background/just_audio_background.dart';
import 'acesso.dart';
import 'biblioteca_usuario.dart';
import 'catalogo.dart';
import 'config.dart';
import 'downloads.dart';
import 'radio.dart';
import 'telemetria.dart';
import 'web_tocador.dart';

/// Player unico do app: fila, tocar/pausar, proxima/anterior, embaralhar,
/// repetir e timer para dormir.
class PlayerService extends ChangeNotifier {
  PlayerService._() {
    _audio.playerStateStream.listen((_) => notifyListeners());
    // Quem troca de faixa e o player nativo (lista gapless): continua funcionando
    // com a tela apagada, mesmo se o Android suspender o codigo Dart.
    _audio.currentIndexStream.listen(_mudouIndice);
    _audio.playbackEventStream.listen((_) {}, onError: _erroNativo);
    final w = _w;
    if (w != null) {
      // Web (iPhone): um unico <audio> reaproveitado, ver web_tocador_web.dart.
      w.aoTerminar = _webTerminou;
      w.aoErro = _webErro;
      w.aoMudarEstado = notifyListeners;
      w.aoProxima = () => proxima();
      w.aoAnterior = () => anterior();
    }
  }
  static final PlayerService instancia = PlayerService._();

  final AudioPlayer _audio = AudioPlayer();
  final WebTocador? _w = kIsWeb ? WebTocador() : null;
  List<int> _ordem = []; // so web: ordem de reproducao (indices da fila)
  int _pos = 0; // so web: posicao dentro de _ordem
  final Random _rng = Random();
  ConcatenatingAudioSource _fonte = ConcatenatingAudioSource(children: []);
  String _appId = '';
  String? _marcado; // faixa ja registrada como recente/telemetria
  List<Faixa> _fila = [];
  int _indice = -1;
  bool embaralhar = false;
  bool modoRadio = false; // true enquanto toca a Radio Onda Plural (ao vivo)
  int repetir = 0; // 0 = nao, 1 = fila toda, 2 = uma faixa
  String? erro;
  Timer? _sono;
  Timer? _telemetria;
  DateTime? sonoAte;

  List<Faixa> get fila => List.unmodifiable(_fila);
  int get indice => _indice;
  Faixa? get atual =>
      (_indice >= 0 && _indice < _fila.length) ? _fila[_indice] : null;
  bool get tocando => _w != null ? _w.tocando : _audio.playing;
  Stream<Duration> get posicao => _w != null ? _w.posicao : _audio.positionStream;
  Stream<Duration?> get duracao => _w != null ? _w.duracao : _audio.durationStream;

  // ---------- Web (um unico elemento de audio) ----------
  void _webOrdem() {
    final n = _fila.length;
    final cur = _indice.clamp(0, n == 0 ? 0 : n - 1);
    final resto = [for (var i = 0; i < n; i++) if (i != cur) i];
    if (embaralhar) resto.shuffle(_rng);
    if (embaralhar) {
      _ordem = [cur, ...resto];
      _pos = 0;
    } else {
      _ordem = [for (var i = 0; i < n; i++) i];
      _pos = cur;
    }
  }

  Future<void> _webTocarIndice(int i) async {
    final w = _w;
    if (w == null || i < 0 || i >= _fila.length) return;
    _indice = i;
    final f = _fila[i];
    erro = null;
    _marcarInicio(f);
    notifyListeners();
    final local = DownloadService.i.fonteLocal(f.id);
    final url = local ?? (modoRadio ? urlRadioStream : urlAudio(f.id, _appId));
    await w.carregar(url,
        titulo: f.tituloCompleto,
        artista: f.artista,
        arte: (f.foto != null && f.foto!.startsWith('http')) ? f.foto : null,
        aoVivo: modoRadio);
    notifyListeners();
  }

  Future<void> _webAvancar(int passo, {bool automatico = false}) async {
    if (_fila.isEmpty || _ordem.isEmpty) return;
    if (automatico && repetir == 2) {
      _w?.ir(Duration.zero);
      await _w?.tocar();
      return;
    }
    var np = _pos + passo;
    if (np >= _ordem.length) {
      if (repetir == 1 || !automatico) {
        if (embaralhar) _webOrdem();
        np = 0;
      } else {
        _w?.pausar();
        return;
      }
    }
    if (np < 0) np = _ordem.length - 1;
    _pos = np;
    await _webTocarIndice(_ordem[np]);
  }

  void _webTerminou() {
    if (modoRadio) return;
    _webAvancar(1, automatico: true);
  }

  void _webErro(String e) {
    if (_indice < 0 || _indice >= _fila.length) return;
    _diagnosticarErro(e, _indice);
  }

  Future<void> tocarLista(List<Faixa> lista, int indice,
      {bool aleatorio = false}) async {
    if (lista.isEmpty) return;
    final dl = DownloadService.i;
    if (dl.modoOffline) {
      // Modo offline: so entram na fila as musicas ja baixadas.
      final alvo = indice < lista.length ? lista[indice] : null;
      final baixadas = lista.where((f) => dl.estaBaixada(f.id)).toList();
      if (baixadas.isEmpty) {
        erro = 'Modo offline: nenhuma dessas músicas está baixada.';
        notifyListeners();
        return;
      }
      final novo =
          alvo == null ? -1 : baixadas.indexWhere((f) => f.id == alvo.id);
      lista = baixadas;
      indice = novo < 0 ? 0 : novo;
    }
    if (modoRadio) {
      modoRadio = false;
      RadioService.i.parar();
    }
    _fila = List.of(lista);
    embaralhar = aleatorio;
    erro = null;
    _marcado = null;
    final alvo = aleatorio ? _rng.nextInt(_fila.length) : indice;
    _indice = alvo;
    _marcarInicio(_fila[alvo]);
    notifyListeners();
    try {
      _appId = await AcessoService.i.obterId();
      if (_w != null) {
        _webOrdem();
        await _webTocarIndice(alvo);
        notifyListeners();
        return;
      }
      _fonte = ConcatenatingAudioSource(children: [for (final f in _fila) _fonteDe(f)]);
      await _audio.setLoopMode(_modoRepetir());
      await _audio.setShuffleModeEnabled(embaralhar);
      await _audio.setAudioSource(_fonte,
          initialIndex: alvo, initialPosition: Duration.zero);
      if (embaralhar) await _audio.shuffle();
      _audio.play();
    } catch (e) {
      erro = 'Nao foi possivel tocar: $e';
    }
    notifyListeners();
  }

  AudioSource _fonteDe(Faixa f) {
    final item = MediaItem(
      id: f.id,
      title: f.tituloCompleto,
      artist: f.artista,
      artUri: (f.foto != null && f.foto!.startsWith('http'))
          ? Uri.parse(f.foto!)
          : null,
    );
    final local = DownloadService.i.fonteLocal(f.id);
    if (local != null) {
      return kIsWeb
          ? AudioSource.uri(Uri.parse(local), tag: item)
          : AudioSource.file(local, tag: item);
    }
    final url = urlAudio(f.id, _appId);
    return AudioSource.uri(Uri.parse(url), tag: item);
  }

  /// Toca a Radio Onda Plural ao vivo (o mini-player e a notificacao funcionam como nas musicas).
  Future<void> tocarRadio() async {
    if (urlRadioStream.isEmpty) return;
    if (!modoRadio) RadioService.i.iniciar();
    modoRadio = true;
    _fila = [Faixa('radio', 'Rádio Onda Plural', 'Ao vivo', '', null, null)];
    _indice = 0;
    embaralhar = false;
    erro = null;
    _marcado = 'radio'; // nao entra em "tocadas recentemente" nem na telemetria
    notifyListeners();
    try {
      if (_w != null) {
        _ordem = [0];
        _pos = 0;
        await _w.carregar(urlRadioStream,
            titulo: 'Rádio Onda Plural', artista: 'Ao vivo', aoVivo: true);
        notifyListeners();
        return;
      }
      _fonte = ConcatenatingAudioSource(children: [
        AudioSource.uri(Uri.parse(urlRadioStream),
            tag: MediaItem(
                id: 'radio', title: 'Rádio Onda Plural', artist: 'Ao vivo'))
      ]);
      await _audio.setLoopMode(LoopMode.off);
      await _audio.setShuffleModeEnabled(false);
      await _audio.setAudioSource(_fonte);
      _audio.play();
    } catch (e) {
      erro = 'Nao foi possivel tocar a radio: $e';
    }
    notifyListeners();
  }

  LoopMode _modoRepetir() => switch (repetir) {
        1 => LoopMode.all,
        2 => LoopMode.one,
        _ => LoopMode.off,
      };

  void _marcarInicio(Faixa f) {
    if (_marcado == f.id) return;
    _marcado = f.id;
    MinhaBiblioteca.i.registrarRecente(f);
    _agendarTelemetria(f);
  }

  void _mudouIndice(int? i) {
    if (i == null || i < 0 || i >= _fila.length) return;
    _indice = i;
    erro = null;
    _marcarInicio(_fila[i]);
    notifyListeners();
  }

  /// Falha ao abrir uma faixa: descobre o motivo no servidor (limite diario, sessao
  /// expirada, conta bloqueada) e mostra uma mensagem clara; senao pula a faixa.
  void _erroNativo(Object e, StackTrace st) {
    if (_w != null) return;
    final i = _audio.currentIndex; // PlayerException nao informa o indice; a faixa com erro e a atual
    _diagnosticarErro(e, i);
  }

  Future<void> _diagnosticarErro(Object e, int? i) async {
    String? motivo;
    if (i != null &&
        i >= 0 &&
        i < _fila.length &&
        urlBackend.isNotEmpty &&
        DownloadService.i.caminho(_fila[i].id) == null) {
      try {
        final r = await http
            .get(Uri.parse(urlAudio(_fila[i].id, _appId)), headers: {'Range': 'bytes=0-0'})
            .timeout(const Duration(seconds: 8));
        if (r.statusCode >= 400) {
          String? cod;
          try {
            cod = (jsonDecode(r.body) as Map)['erro']?.toString();
          } catch (_) {}
          if (r.statusCode == 429 && cod == 'limite_diario') {
            motivo = 'Limite diario de musicas atingido. Volte amanha ou assine o Premium.';
          } else if (r.statusCode == 401) {
            motivo = 'Sua sessao expirou. Saia da conta e entre de novo.';
          } else if (cod == 'conta_bloqueada') {
            motivo = 'Esta conta esta bloqueada.';
          }
        }
      } catch (_) {}
    }
    if (motivo != null) {
      erro = motivo;
      notifyListeners();
      if (_w != null) {
        _w.pausar();
      } else {
        await _audio.pause();
      }
      return;
    }
    erro = 'Nao foi possivel tocar: $e';
    notifyListeners();
    if (_w != null) {
      if (_pos + 1 < _ordem.length) _webAvancar(1, automatico: true);
      return;
    }
    if (_audio.hasNext) _audio.seekToNext();
  }

  Future<void> tocarIndice(int i) async {
    if (i < 0 || i >= _fila.length) return;
    erro = null;
    if (_w != null) {
      final k = _ordem.indexOf(i);
      if (k >= 0) _pos = k;
      await _webTocarIndice(i);
      return;
    }
    try {
      await _audio.seek(Duration.zero, index: i);
      _audio.play();
    } catch (e) {
      erro = 'Nao foi possivel tocar: $e';
    }
    notifyListeners();
  }

  /// So conta como "ouvida" depois de 8 segundos na mesma musica (pular rapido nao conta).
  void _agendarTelemetria(Faixa f) {
    _telemetria?.cancel();
    _telemetria = Timer(const Duration(seconds: 8), () {
      if (atual?.id == f.id && tocando) {
        TelemetriaService.i.registrarPlay(f, Catalogo.generoDe(f.artistaId));
      }
    });
  }

  Future<void> alternar() async {
    if (_w != null) {
      tocando ? _w.pausar() : await _w.tocar();
      notifyListeners();
      return;
    }
    _audio.playing ? await _audio.pause() : _audio.play();
    notifyListeners();
  }

  Future<void> proxima() async {
    if (_fila.isEmpty || modoRadio) return;
    if (_w != null) return _webAvancar(1);
    await _audio.seekToNext();
    if (!_audio.playing) _audio.play();
  }

  Future<void> anterior() async {
    if (modoRadio) return;
    if (_w != null) {
      if (_w.posicaoAtual.inSeconds > 3) {
        _w.ir(Duration.zero);
      } else {
        await _webAvancar(-1);
      }
      return;
    }
    if ((await _audio.position).inSeconds > 3) {
      await _audio.seek(Duration.zero);
    } else {
      await _audio.seekToPrevious();
    }
  }

  Future<void> ir(Duration d) async {
    if (_w != null) {
      _w.ir(d);
      return;
    }
    await _audio.seek(d);
  }

  void alternarEmbaralhar() {
    embaralhar = !embaralhar;
    if (_w != null) {
      _webOrdem();
      notifyListeners();
      return;
    }
    _audio.setShuffleModeEnabled(embaralhar);
    if (embaralhar) _audio.shuffle();
    notifyListeners();
  }

  void alternarRepetir() {
    repetir = (repetir + 1) % 3;
    if (_w == null) _audio.setLoopMode(_modoRepetir());
    notifyListeners();
  }

  /// Poe a musica logo depois da que esta tocando (com embaralhar ligado a ordem e aleatoria).
  void tocarAProxima(Faixa f) {
    if (_fila.isEmpty || modoRadio) {
      tocarLista([f], 0);
      return;
    }
    final pos = _indice + 1 > _fila.length ? _fila.length : _indice + 1;
    _fila.insert(pos, f);
    if (_w != null) {
      _webOrdem();
    } else {
      _fonte.insert(pos, _fonteDe(f));
    }
    notifyListeners();
  }

  /// Poe a musica no fim da fila.
  void adicionarNaFila(Faixa f) {
    if (_fila.isEmpty || modoRadio) {
      tocarLista([f], 0);
      return;
    }
    _fila.add(f);
    if (_w != null) {
      _webOrdem();
    } else {
      _fonte.add(_fonteDe(f));
    }
    notifyListeners();
  }

  void reordenar(int de, int para) {
    if (de < 0 || de >= _fila.length) return;
    final atual = this.atual;
    if (para > de) para -= 1;
    final f = _fila.removeAt(de);
    _fila.insert(para, f);
    if (atual != null) _indice = _fila.indexOf(atual);
    if (_w != null) {
      _webOrdem();
    } else {
      _fonte.move(de, para);
    }
    notifyListeners();
  }

  /// Para tudo e esvazia a fila (usado ao sair da conta).
  Future<void> pararTudo() async {
    _sono?.cancel();
    _sono = null;
    sonoAte = null;
    try {
      if (modoRadio) RadioService.i.parar();
      if (_w != null) {
        _w.parar();
      } else {
        await _audio.stop();
      }
    } catch (_) {}
    _fila = [];
    _indice = -1;
    modoRadio = false;
    erro = null;
    notifyListeners();
  }

  /// Timer para dormir: pausa a musica depois de [d]. null cancela.
  void agendarSono(Duration? d) {
    _sono?.cancel();
    _sono = null;
    sonoAte = null;
    if (d != null) {
      sonoAte = DateTime.now().add(d);
      _sono = Timer(d, () {
        _w != null ? _w.pausar() : _audio.pause();
        sonoAte = null;
        notifyListeners();
      });
    }
    notifyListeners();
  }
}
