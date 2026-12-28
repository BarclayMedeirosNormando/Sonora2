import 'dart:async';
import 'dart:ui' as ui;
import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'widgets.dart';

/// Foto desfocada, feita uma vez so numa imagem bem pequena e guardada. Ampliada na
/// tela ela fica lisa, e o celular nao precisa refazer o desfoque a cada quadro.
final Map<String, Future<ui.Image?>> _cacheFundo = {};
final Map<String, ui.Image> _prontas = {}; // as mesmas, ja feitas: aparecem sem esperar

Future<ui.Image?> _desfocar(String foto) {
  final pronta = _cacheFundo.remove(foto);
  if (pronta != null) return _cacheFundo[foto] = pronta; // usada agora: vai para o fim
  if (_cacheFundo.length >= 24) {
    final maisAntiga = _cacheFundo.keys.first;
    _cacheFundo.remove(maisAntiga);
    _prontas.remove(maisAntiga);
  }
  return _cacheFundo[foto] = _gerar(foto).then<ui.Image?>((img) {
    if (img != null) _prontas[foto] = img;
    return img;
  }).catchError((_) {
    _cacheFundo.remove(foto);
    return null;
  });
}

Future<ui.Image?> _gerar(String foto) async {
  const lado = 72.0;
  final info = await _abrir(ResizeImage(CachedNetworkImageProvider(foto), width: 144));
  final img = info.image;
  final menor = img.width < img.height ? img.width : img.height;
  final origem = Rect.fromCenter(
      center: Offset(img.width / 2, img.height / 2),
      width: menor.toDouble(),
      height: menor.toDouble());
  final gravador = ui.PictureRecorder();
  const area = Rect.fromLTWH(0, 0, lado, lado);
  Canvas(gravador, area).drawImageRect(
      img,
      origem,
      area,
      Paint()
        ..filterQuality = FilterQuality.medium
        ..imageFilter =
            ui.ImageFilter.blur(sigmaX: 7, sigmaY: 7, tileMode: TileMode.clamp));
  final desenho = gravador.endRecording();
  final pronta = await desenho.toImage(lado.toInt(), lado.toInt());
  desenho.dispose();
  info.dispose();
  return pronta;
}

Future<ImageInfo> _abrir(ImageProvider p) {
  final c = Completer<ImageInfo>();
  final fluxo = p.resolve(ImageConfiguration.empty);
  late final ImageStreamListener ouvinte;
  ouvinte = ImageStreamListener((info, _) {
    fluxo.removeListener(ouvinte);
    c.isCompleted ? info.dispose() : c.complete(info);
  }, onError: (e, _) {
    fluxo.removeListener(ouvinte);
    if (!c.isCompleted) c.completeError(e);
  });
  fluxo.addListener(ouvinte);
  return c.future;
}

/// Fundo com a foto do artista desfocada e escurecida; troca suave de uma musica
/// para outra. Sem foto, usa o degrade da cor do artista.
class FundoFoto extends StatefulWidget {
  final String? foto;
  final String texto;
  final Widget child;
  const FundoFoto(
      {super.key, required this.foto, required this.texto, required this.child});
  @override
  State<FundoFoto> createState() => _FundoFotoState();
}

class _FundoFotoState extends State<FundoFoto> {
  late ui.Image? _img = _prontas[widget.foto];
  late String? _fotoDaImg = _img == null ? null : widget.foto;

  @override
  void initState() {
    super.initState();
    _carregar();
  }

  @override
  void didUpdateWidget(covariant FundoFoto old) {
    super.didUpdateWidget(old);
    if (old.foto != widget.foto) _carregar();
  }

  Future<void> _carregar() async {
    final foto = widget.foto;
    final img = foto != null && foto.startsWith('http') ? await _desfocar(foto) : null;
    if (!mounted || widget.foto != foto || (img == _img && foto == _fotoDaImg)) return;
    setState(() {
      _img = img;
      _fotoDaImg = foto;
    });
  }

  @override
  Widget build(BuildContext context) => Stack(fit: StackFit.expand, children: [
        const ColoredBox(color: Color(0xFF121212)),
        RepaintBoundary(
          child: Stack(fit: StackFit.expand, children: [
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 600),
              layoutBuilder: (atual, antigos) => Stack(
                  fit: StackFit.expand,
                  children: [...antigos, if (atual != null) atual]),
              child: _img == null
                  ? FundoDegrade(
                      key: const ValueKey('degrade'),
                      foto: widget.foto,
                      texto: widget.texto,
                      child: const SizedBox.expand())
                  : RawImage(
                      key: ValueKey(_fotoDaImg),
                      image: _img,
                      fit: BoxFit.cover,
                      filterQuality: FilterQuality.medium),
            ),
            // escurece para o texto branco e o verde continuarem faceis de ler
            const DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0x73121212), Color(0x8C121212), Color(0xE6121212)],
                  stops: [0.0, 0.5, 1.0],
                ),
              ),
            ),
          ]),
        ),
        widget.child,
      ]);
}
