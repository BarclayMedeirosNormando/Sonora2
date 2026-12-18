import 'package:flutter/material.dart';
import 'player.dart';
import 'radio.dart';
import 'widgets.dart';

const Color _roxoRadio = Color(0xFF7A3CFF);

/// Cartao da Radio na tela Inicio.
class CartaoRadio extends StatefulWidget {
  const CartaoRadio({super.key});
  @override
  State<CartaoRadio> createState() => _CartaoRadioState();
}

class _CartaoRadioState extends State<CartaoRadio> {
  @override
  void initState() {
    super.initState();
    RadioService.i.iniciar();
  }

  @override
  void dispose() {
    RadioService.i.parar();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final p = PlayerService.instancia;
    final r = RadioService.i;
    return ListenableBuilder(
      listenable: Listenable.merge([p, r]),
      builder: (context, _) {
        final noAr = p.modoRadio && p.tocando;
        final linha = r.boletim
            ? 'Boletim de notícias'
            : (r.musica.isEmpty
                ? 'Toque para ouvir'
                : (r.artista.isEmpty ? r.musica : '${r.artista} - ${r.musica}'));
        return Material(
          color: const Color(0xFF242424),
          borderRadius: BorderRadius.circular(12),
          child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: () => Navigator.push(
                context,
                MaterialPageRoute(
                    fullscreenDialog: true, builder: (_) => const RadioTela())),
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(
                      color: _roxoRadio, borderRadius: BorderRadius.circular(8)),
                  child: const Icon(Icons.radio, size: 30, color: Colors.white),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          Container(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 6, vertical: 1),
                            decoration: BoxDecoration(
                                color: Colors.redAccent,
                                borderRadius: BorderRadius.circular(4)),
                            child: const Text('Ao vivo',
                                style: TextStyle(
                                    fontSize: 11, color: Colors.white)),
                          ),
                          const SizedBox(width: 6),
                          Expanded(
                            child: Text(r.boletim ? 'Notícias' : r.programa,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                    fontSize: 12, color: cinzaTexto)),
                          ),
                        ]),
                        const SizedBox(height: 2),
                        const Text('Rádio Onda Plural',
                            style: TextStyle(
                                fontSize: 15, fontWeight: FontWeight.w600)),
                        Text(linha,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                                fontSize: 12, color: cinzaTexto)),
                      ]),
                ),
                IconButton.filled(
                  style: IconButton.styleFrom(
                      backgroundColor: Colors.white,
                      foregroundColor: const Color(0xFF121212)),
                  tooltip: noAr ? 'Pausar' : 'Ouvir',
                  icon: Icon(noAr ? Icons.pause : Icons.play_arrow),
                  onPressed: () =>
                      p.modoRadio ? p.alternar() : p.tocarRadio(),
                ),
              ]),
            ),
          ),
        );
      },
    );
  }
}

/// Tela cheia da Radio (ao vivo: sem barra de progresso nem avancar).
class RadioTela extends StatefulWidget {
  const RadioTela({super.key});
  @override
  State<RadioTela> createState() => _RadioTelaState();
}

class _RadioTelaState extends State<RadioTela> {
  @override
  void initState() {
    super.initState();
    RadioService.i.iniciar();
  }

  @override
  void dispose() {
    RadioService.i.parar();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final p = PlayerService.instancia;
    final r = RadioService.i;
    return Scaffold(
      body: SafeArea(
        child: ListenableBuilder(
          listenable: Listenable.merge([p, r]),
          builder: (context, _) {
            final noAr = p.modoRadio && p.tocando;
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: 24),
              child: Column(children: [
                Row(children: [
                  IconButton(
                      tooltip: 'Fechar',
                      icon: const Icon(Icons.keyboard_arrow_down, size: 30),
                      onPressed: () => Navigator.pop(context)),
                  const Expanded(
                      child: Text('Rádio Onda Plural',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 13, color: cinzaTexto))),
                  const SizedBox(width: 48),
                ]),
                const Spacer(),
                r.boletim
                    ? Container(
                        width: 260,
                        height: 260,
                        decoration: BoxDecoration(
                            color: _roxoRadio,
                            borderRadius: BorderRadius.circular(31)),
                        child: const Icon(Icons.radio,
                            size: 110, color: Colors.white))
                    : capa(r.artista.isEmpty ? 'Rádio Onda Plural' : r.artista,
                        tamanho: 260, quadrada: true, foto: r.arte),
                const SizedBox(height: 20),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                      color: Colors.redAccent,
                      borderRadius: BorderRadius.circular(4)),
                  child: const Text('Ao vivo',
                      style: TextStyle(fontSize: 12, color: Colors.white)),
                ),
                const SizedBox(height: 12),
                Text(r.musica.isEmpty ? 'Rádio Onda Plural' : r.musica,
                    textAlign: TextAlign.center,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 20, fontWeight: FontWeight.w700)),
                const SizedBox(height: 4),
                Text(r.boletim ? '' : r.artista,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 15, color: cinzaTexto)),
                if (r.programa.isNotEmpty && !r.boletim) ...[
                  const SizedBox(height: 6),
                  Text(r.programa,
                      style: const TextStyle(fontSize: 13, color: _roxoRadio)),
                ],
                const SizedBox(height: 20),
                if (p.erro != null && p.modoRadio)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(p.erro!,
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                            fontSize: 12, color: Colors.redAccent)),
                  ),
                IconButton.filled(
                  iconSize: 38,
                  style: IconButton.styleFrom(
                      backgroundColor: Colors.white,
                      foregroundColor: const Color(0xFF121212),
                      minimumSize: const Size(72, 72)),
                  tooltip: noAr ? 'Pausar' : 'Ouvir',
                  icon: Icon(noAr ? Icons.pause : Icons.play_arrow),
                  onPressed: () =>
                      p.modoRadio ? p.alternar() : p.tocarRadio(),
                ),
                const Spacer(),
                if (r.proxima.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 16),
                    child: Text('A seguir: ${r.proxima}',
                        textAlign: TextAlign.center,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style:
                            const TextStyle(fontSize: 12, color: cinzaTexto)),
                  ),
              ]),
            );
          },
        ),
      ),
    );
  }
}
