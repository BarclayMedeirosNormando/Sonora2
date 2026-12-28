import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;
import 'config.dart';
import 'downloads.dart';

/// Acorda o servidor quando o app abre (ou volta depois de um tempo parado), para a
/// primeira musica nao esperar ele ligar. E uma chamada minima: nao le o Drive, nao
/// conta na cota diaria e nao mantem o servidor ligado.
class Aquecedor with WidgetsBindingObserver {
  Aquecedor._();
  static final Aquecedor i = Aquecedor._();
  static const _intervalo = Duration(minutes: 10);
  DateTime? _ultima;

  void iniciar() {
    if (_ultima != null) return;
    WidgetsBinding.instance.addObserver(this);
    _chamar();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _chamar();
  }

  Future<void> _chamar() async {
    final agora = DateTime.now();
    if (urlBackend.isEmpty || DownloadService.i.modoOffline) return;
    if (_ultima != null && agora.difference(_ultima!) < _intervalo) return;
    _ultima = agora;
    try {
      await http.get(Uri.parse('$urlBackend/')).timeout(const Duration(seconds: 20));
    } catch (_) {
      // so para acordar: a resposta nao importa
    }
  }
}
