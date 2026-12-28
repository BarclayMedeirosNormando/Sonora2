import 'package:flutter/material.dart';
import 'player.dart';
import 'player_tela.dart';
import 'radio_tela.dart';

/// Tela cheia do que esta tocando (musica ou radio).
Widget telaTocando() => PlayerService.instancia.modoRadio
    ? const RadioTela()
    : const PlayerTela();

/// Rota do player: sobe da parte de baixo e fecha arrastando para baixo,
/// acompanhando o dedo.
class RotaPlayer extends PageRoute<void> {
  /// [jaAberta]: a tela ja subiu com o dedo (ver ArrastarParaAbrir), entao nao anima de novo.
  RotaPlayer({this.jaAberta = false}) : super(fullscreenDialog: true);
  final bool jaAberta;
  bool _peloDedo = false; // enquanto o dedo manda, o movimento e 1 para 1

  static RotaPlayer? de(BuildContext context) {
    final r = ModalRoute.of(context);
    return r is RotaPlayer ? r : null;
  }

  @override
  Color? get barrierColor => null;
  @override
  String? get barrierLabel => null;
  @override
  bool get maintainState => true;
  @override
  Duration get transitionDuration =>
      jaAberta ? Duration.zero : const Duration(milliseconds: 340);
  @override
  Duration get reverseTransitionDuration => const Duration(milliseconds: 280);

  @override
  Widget buildPage(BuildContext context, Animation<double> animation,
          Animation<double> secondaryAnimation) =>
      GestureDetector(
        onVerticalDragStart: aoComecar,
        onVerticalDragUpdate: aoArrastar,
        onVerticalDragEnd: aoSoltar,
        onVerticalDragCancel: aoCancelar,
        child: telaTocando(),
      );

  double _altura(double v) {
    if (_peloDedo) return v;
    return controller?.status == AnimationStatus.reverse
        ? Curves.easeInCubic.transform(v)
        : Curves.easeOutCubic.transform(v);
  }

  @override
  Widget buildTransitions(BuildContext context, Animation<double> animation,
          Animation<double> secondaryAnimation, Widget child) =>
      AnimatedBuilder(
        animation: animation,
        builder: (_, filho) {
          final v = _altura(animation.value.clamp(0.0, 1.0));
          return FractionalTranslation(
            translation: Offset(0, 1 - v),
            child: ClipRRect(
                borderRadius: BorderRadius.vertical(
                    top: Radius.circular(v >= 1 ? 0 : 22)),
                child: filho),
          );
        },
        child: RepaintBoundary(child: child),
      );

  void aoComecar(DragStartDetails _) {
    final c = controller;
    if (c == null || !isCurrent) return;
    final v = _altura(c.value);
    _peloDedo = true;
    c.value = v;
  }

  void aoArrastar(DragUpdateDetails d) {
    final c = controller;
    final h = navigator?.context.size?.height ?? 0;
    if (c == null || !_peloDedo || h <= 0) return;
    c.value -= (d.primaryDelta ?? 0) / h;
  }

  void aoSoltar(DragEndDetails d) => _terminar(d.primaryVelocity ?? 0);
  void aoCancelar() {
    if (_peloDedo) _terminar(0);
  }

  void _terminar(double velocidade) {
    final c = controller;
    if (c == null || !_peloDedo || !isCurrent) return;
    final fechar = velocidade > 500 || (velocidade > -300 && c.value < 0.75);
    if (fechar) {
      navigator?.pop();
      if (c.isAnimating) {
        c.animateBack(0,
            duration: const Duration(milliseconds: 220), curve: Curves.easeOut);
      }
    } else {
      c
          .animateTo(1,
              duration: const Duration(milliseconds: 200), curve: Curves.easeOut)
          .whenCompleteOrCancel(() {
        if (c.value >= 1) _peloDedo = false;
      });
    }
  }
}

/// Abre o player com um toque ou puxando [child] (o mini-player) para cima:
/// a tela sobe junto com o dedo e volta se for solta no comeco.
class ArrastarParaAbrir extends StatefulWidget {
  final Widget child;
  const ArrastarParaAbrir({super.key, required this.child});
  @override
  State<ArrastarParaAbrir> createState() => _ArrastarParaAbrirState();
}

class _ArrastarParaAbrirState extends State<ArrastarParaAbrir>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this);
  OverlayEntry? _painel;
  bool _soltou = false;
  double _curso = 1; // quanto a tela anda: do mini-player ate o topo

  @override
  void dispose() {
    _tirarPainel();
    _c.dispose();
    super.dispose();
  }

  void _tirarPainel() {
    _painel?.remove();
    _painel?.dispose();
    _painel = null;
  }

  void _comecar(DragStartDetails d) {
    if (_painel != null) return;
    final caixa = context.findRenderObject() as RenderBox?;
    if (caixa == null || !caixa.hasSize) return;
    _curso = caixa.localToGlobal(Offset.zero).dy;
    if (_curso < 100) return;
    _soltou = false;
    _c.value = 0;
    final tela = telaTocando();
    _painel = OverlayEntry(
      builder: (_) => IgnorePointer(
        child: AnimatedBuilder(
          animation: _c,
          builder: (_, filho) => Opacity(
            opacity: (_c.value * 8).clamp(0.0, 1.0),
            child: Transform.translate(
              offset: Offset(0, (1 - _c.value) * _curso),
              child: ClipRRect(
                  borderRadius: BorderRadius.vertical(
                      top: Radius.circular(_c.value >= 1 ? 0 : 22)),
                  child: filho),
            ),
          ),
          child: RepaintBoundary(child: tela),
        ),
      ),
    );
    Overlay.of(context, rootOverlay: true).insert(_painel!);
  }

  void _arrastar(DragUpdateDetails d) {
    if (_painel == null || _soltou) return;
    _c.value -= (d.primaryDelta ?? 0) / _curso;
  }

  Future<void> _soltar(double velocidade) async {
    if (_painel == null || _soltou) return;
    _soltou = true;
    final abrir = velocidade < -400 || (velocidade < 300 && _c.value > 0.3);
    try {
      await _c
          .animateTo(abrir ? 1 : 0,
              duration: const Duration(milliseconds: 220),
              curve: Curves.easeOutCubic)
          .orCancel;
    } on TickerCanceled {
      return;
    }
    if (!mounted) return;
    if (abrir) {
      Navigator.of(context, rootNavigator: true).push(RotaPlayer(jaAberta: true));
      // a rota de verdade ja esta por baixo: tira a copia depois que ela aparecer
      await WidgetsBinding.instance.endOfFrame;
      await WidgetsBinding.instance.endOfFrame;
    }
    if (mounted) _tirarPainel();
  }

  @override
  Widget build(BuildContext context) => GestureDetector(
        onVerticalDragStart: _comecar,
        onVerticalDragUpdate: _arrastar,
        onVerticalDragEnd: (d) => _soltar(d.primaryVelocity ?? 0),
        onVerticalDragCancel: () => _soltar(0),
        child: InkWell(
          onTap: () => Navigator.of(context, rootNavigator: true).push(RotaPlayer()),
          child: widget.child,
        ),
      );
}
