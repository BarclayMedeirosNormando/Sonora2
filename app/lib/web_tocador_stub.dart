import 'dart:async';

/// Stub (Android/desktop): nao usado, o app usa just_audio.
class WebTocador {
  WebTocador();
  bool get tocando => false;
  bool get carregando => false;
  Duration get posicaoAtual => Duration.zero;
  Duration? get duracaoAtual => null;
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
  Future<void> preparar(String id, String url) async {}
  String? preparada(String id) => null;
  void descartarPreparada() {}
  Future<void> tocar() async {}
  void pausar() {}
  void parar() {}
  void ir(Duration d) {}
}
