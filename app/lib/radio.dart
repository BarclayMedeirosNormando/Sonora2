import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'config.dart';

/// O que esta no ar na Radio Onda Plural (musica, programa, a seguir).
/// Consulta o AzuraCast a cada 10 s, so enquanto alguma tela da radio esta aberta ou a radio esta tocando.
class RadioService extends ChangeNotifier {
  RadioService._();
  static final RadioService i = RadioService._();

  bool get disponivel => urlRadioStream.isNotEmpty;
  String musica = '';
  String artista = '';
  String programa = '';
  String proxima = '';
  String? arte;
  bool boletim = false;
  Timer? _timer;
  int _usos = 0;

  void iniciar() {
    _usos++;
    if (_timer != null || !disponivel) return;
    _buscar();
    _timer = Timer.periodic(const Duration(seconds: 10), (_) => _buscar());
  }

  void parar() {
    if (_usos > 0) _usos--;
    if (_usos == 0) {
      _timer?.cancel();
      _timer = null;
    }
  }

  /// Tira repeticoes que vem da etiqueta do arquivo: "A - A" vira "A"; "Artista - B - B" vira "Artista - B".
  static String _limpa(String s) {
    final partes = s.split(' - ').map((e) => e.trim()).where((e) => e.isNotEmpty).toList();
    final out = <String>[];
    for (final p in partes) {
      if (out.isEmpty || out.last.toLowerCase() != p.toLowerCase()) out.add(p);
    }
    return out.join(' - ');
  }

  static bool _apoio(String pl) =>
      RegExp(r'^(vinheta|locutor|hora)', caseSensitive: false).hasMatch(pl);

  Future<void> _buscar() async {
    if (urlRadioNowPlaying.isEmpty) return;
    try {
      final r = await http
          .get(Uri.parse(urlRadioNowPlaying))
          .timeout(const Duration(seconds: 8));
      if (r.statusCode != 200) return;
      dynamic j = jsonDecode(utf8.decode(r.bodyBytes));
      if (j is List) j = j.isEmpty ? <String, dynamic>{} : j.first;
      final agora = (j['now_playing'] as Map?) ?? const {};
      final song = (agora['song'] as Map?) ?? const {};
      final pl = (agora['playlist'] ?? '').toString();
      boletim = pl.toLowerCase().startsWith('boletim');
      if (boletim) {
        musica = 'Boletim de notícias';
        artista = 'Rádio Onda Plural';
        arte = null;
      } else {
        musica = _limpa((song['title'] ?? '').toString());
        artista = (song['artist'] ?? '').toString();
        if (musica.isEmpty) musica = _limpa((song['text'] ?? '').toString());
        final a = (song['art'] ?? '').toString();
        arte = (a.startsWith('http') &&
                !a.contains('generic_song') &&
                !a.contains('localhost'))
            ? a
            : null;
      }
      if (pl.isNotEmpty && !boletim && !_apoio(pl)) programa = pl;
      final prox = ((j['playing_next'] as Map?)?['song'] as Map?) ?? const {};
      proxima = _limpa((prox['text'] ?? '').toString());
      notifyListeners();
    } catch (_) {
      // sem internet ou radio fora do ar: mantem o que ja estava na tela
    }
  }
}
