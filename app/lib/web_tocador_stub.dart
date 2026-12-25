import 'dart:async';

/// Stub (Android/desktop): nao usado, o app usa just_audio.
class WebTocador {
  WebTocador();
  bool get tocando => false;
  Duration get posicaoAtual => Duration.zero;
  final Stream<Duration> posicao = const Stream.empty();
  final Stream<Duration?> duracao = const Stream.empty();
  void Function()? aoTerminar;
  void Function(String)? aoErro;
  void Function()? aoMudarEstado;
  void Function()? aoPlay;
  void Function()? aoPause;
  void Function()? aoProxima;
  void Function()? aoAnterior;
  Future<void> carregar(String url,
      {String titulo = '', String artista = '', String? arte, bool aoVivo = false}) async {}
  Future<void> tocar() async {}
  void pausar() {}
  void parar() {}
  void ir(Duration d) {}
}
