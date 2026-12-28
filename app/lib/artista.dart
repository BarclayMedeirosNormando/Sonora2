import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'catalogo.dart';
import 'downloads_tela.dart';
import 'fundo_foto.dart';
import 'player.dart';
import 'widgets.dart';

class TelaArtista extends StatefulWidget {
  final Catalogo cat;
  final ArtistaResumo artista;
  const TelaArtista(this.cat, this.artista, {super.key});
  @override
  State<TelaArtista> createState() => _TelaArtistaState();
}

class _TelaArtistaState extends State<TelaArtista> {
  late final Future<PaginaArtista> _pagina = widget.cat.paginaDe(widget.artista);
  final _rolagem = ScrollController();

  @override
  void dispose() {
    _rolagem.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final a = widget.artista;
    final tela = MediaQuery.of(context).size;
    final larga = tela.width > 700;
    final alto = larga ? 300.0 : (tela.width * 0.92).clamp(260.0, tela.height * 0.5);
    return Moldura(
      atrasDaBarra: true,
      corpo: CustomScrollView(controller: _rolagem, slivers: [
        SliverAppBar(
          pinned: true,
          expandedHeight: alto,
          backgroundColor: const Color(0xFF121212),
          // o nome so aparece na barra depois que a foto encolhe
          title: AnimatedBuilder(
            animation: _rolagem,
            builder: (_, filho) {
              final rolou = _rolagem.hasClients ? _rolagem.offset : 0.0;
              final fim = alto - kToolbarHeight;
              return Opacity(
                  opacity: ((rolou - fim + 60) / 50).clamp(0.0, 1.0), child: filho);
            },
            child: Text(a.nome,
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          ),
          flexibleSpace: FlexibleSpaceBar(
            collapseMode: CollapseMode.parallax,
            background: larga ? _topoLargo(a) : _topoCelular(a),
          ),
        ),
        FutureBuilder<PaginaArtista>(
          future: _pagina,
          builder: (context, snap) {
            if (snap.hasError) {
              return SliverFillRemaining(
                  hasScrollBody: false,
                  child: Center(child: Text('${snap.error}')));
            }
            if (!snap.hasData) {
              return const SliverFillRemaining(child: EsqueletoLista());
            }
            final faixas = snap.data!.faixas;
            final populares = snap.data!.populares;
            final p = PlayerService.instancia;
            return SliverMainAxisGroup(slivers: [
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: BotoesTocar(
                    aoTocar: () => p.tocarLista(faixas, 0),
                    aoAleatorio: () => p.tocarLista(faixas, 0, aleatorio: true),
                    extra: BotaoBaixarLote(faixas, nome: a.nome),
                  ),
                ),
              ),
              if (populares.isNotEmpty) ...[
                SliverToBoxAdapter(child: secao('Mais tocadas')),
                SliverList.builder(
                  itemCount: populares.length,
                  itemBuilder: (_, i) => Row(children: [
                    SizedBox(
                      width: 36,
                      child: Text('${i + 1}',
                          textAlign: TextAlign.end,
                          style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w600,
                              color: cinzaTexto)),
                    ),
                    Expanded(
                      child: LinhaFaixa(
                          faixa: populares[i],
                          onTap: () => p.tocarLista(populares, i)),
                    ),
                  ]),
                ),
              ],
              SliverToBoxAdapter(child: secao('Músicas')),
              // so monta as linhas que aparecem na tela (artistas com centenas de musicas)
              SliverList.builder(
                itemCount: faixas.length,
                itemBuilder: (_, i) => LinhaFaixa(
                    faixa: faixas[i], onTap: () => p.tocarLista(faixas, i)),
              ),
            ]);
          },
        ),
      ]),
    );
  }

  /// O nome grande some logo que a pagina rola (o da barra aparece no lugar).
  Widget _sumindo(Widget filho) => AnimatedBuilder(
        animation: _rolagem,
        builder: (_, f) => Opacity(
            opacity: (1 - (_rolagem.hasClients ? _rolagem.offset : 0.0) / 110)
                .clamp(0.0, 1.0),
            child: f),
        child: filho,
      );

  Widget _nome(ArtistaResumo a, double tamanho) => Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(a.nome,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                    fontSize: tamanho,
                    height: 1.1,
                    fontWeight: FontWeight.w800,
                    shadows: const [Shadow(color: Color(0x99000000), blurRadius: 16)])),
            const SizedBox(height: 6),
            Text('${a.genero} · ${a.faixas} músicas',
                style: const TextStyle(fontSize: 14, color: Color(0xFFD6D6D6))),
          ]);

  /// Celular: foto de ponta a ponta, sumindo no preto do app.
  Widget _topoCelular(ArtistaResumo a) => Stack(fit: StackFit.expand, children: [
        _fotoGrande(a),
        const DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [Color(0x66121212), Color(0x00121212), Color(0xFF121212)],
              stops: [0.0, 0.35, 1.0],
            ),
          ),
        ),
        Positioned(left: 20, right: 20, bottom: 12, child: _sumindo(_nome(a, 34))),
      ]);

  /// Computador/tablet: a foto inteira ao lado do nome, sobre ela mesma desfocada.
  Widget _topoLargo(ArtistaResumo a) => FundoFoto(
        foto: a.foto,
        texto: a.nome,
        child: Align(
          alignment: Alignment.bottomLeft,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(28, 0, 28, 24),
            child: Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
              capa(a.nome, tamanho: 190, quadrada: true, foto: a.foto),
              const SizedBox(width: 24),
              Expanded(child: _sumindo(_nome(a, 46))),
            ]),
          ),
        ),
      );

  Widget _fotoGrande(ArtistaResumo a) {
    final normal = LayoutBuilder(
      builder: (_, c) => OverflowBox(
        maxWidth: c.maxWidth,
        maxHeight: c.maxWidth > c.maxHeight ? c.maxWidth : c.maxHeight,
        child: a.foto == null || !a.foto!.startsWith('http')
            ? ColoredBox(
                color: corDe(a.nome),
                child: Center(
                    child: Text(inicial(a.nome),
                        style: const TextStyle(
                            fontSize: 120, fontWeight: FontWeight.w700))))
            : CachedNetworkImage(
                imageUrl: a.foto!,
                fit: BoxFit.cover,
                width: double.infinity,
                height: double.infinity,
                errorWidget: (_, __, ___) => ColoredBox(color: corDe(a.nome))),
      ),
    );
    return ClipRect(child: normal);
  }
}

class TelaGenero extends StatelessWidget {
  final Catalogo cat;
  final Genero genero;
  const TelaGenero(this.cat, this.genero, {super.key});

  Future<void> _aleatorio() async {
    final artistas = cat.doGenero(genero.nome)..shuffle();
    final faixas = <Faixa>[];
    // le os artistas ao mesmo tempo (um por vez demorava, principalmente na web)
    final listas = await Future.wait([
      for (final a in artistas.take(25))
        cat.faixasDe(a).catchError((_) => <Faixa>[])
    ]);
    for (final l in listas) {
      faixas.addAll(l);
    }
    faixas.shuffle();
    await PlayerService.instancia.tocarLista(faixas, 0);
  }

  @override
  Widget build(BuildContext context) {
    final artistas = cat.doGenero(genero.nome);
    return Moldura(
      appBar: AppBar(title: Text(genero.nome)),
      corpo: ListView(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
          child: Row(children: [
            Container(
              width: 96,
              height: 96,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                  gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: gradienteDe(genero.nome)),
                  borderRadius: BorderRadius.circular(12)),
              child: Icon(iconeDe(genero.nome), size: 44, color: Colors.white),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Gênero',
                        style: TextStyle(fontSize: 13, color: cinzaTexto)),
                    const SizedBox(height: 4),
                    Text('${genero.artistas} artistas · ${genero.faixas} músicas',
                        style: const TextStyle(fontSize: 15)),
                  ]),
            ),
          ]),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
          child: FilledButton.icon(
            style: FilledButton.styleFrom(
                backgroundColor: verde,
                foregroundColor: Colors.black,
                minimumSize: const Size.fromHeight(44)),
            onPressed: _aleatorio,
            icon: const Icon(Icons.shuffle),
            label: const Text('Tocar aleatório'),
          ),
        ),
        ListaDeArtistas(cat, artistas, rolavel: false),
      ]),
    );
  }
}

/// Lista de artistas (foto, nome, genero e quantidade de musicas).
class ListaDeArtistas extends StatelessWidget {
  final Catalogo cat;
  final List<ArtistaResumo> artistas;
  final bool rolavel;
  const ListaDeArtistas(this.cat, this.artistas,
      {super.key, this.rolavel = true});

  @override
  Widget build(BuildContext context) => ListView.builder(
        shrinkWrap: !rolavel,
        physics: rolavel ? null : const NeverScrollableScrollPhysics(),
        itemCount: artistas.length,
        itemBuilder: (_, i) {
          final a = artistas[i];
          return ListTile(
            leading: capa(a.nome, tamanho: 48, foto: a.foto),
            title: Text(a.nome, maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Text('${a.genero} · ${a.faixas} músicas'),
            onTap: () => Navigator.push(context,
                MaterialPageRoute(builder: (_) => TelaArtista(cat, a))),
          );
        },
      );
}

/// Grade 2 colunas de generos.
class GradeGeneros extends StatelessWidget {
  final Catalogo cat;
  const GradeGeneros(this.cat, {super.key});

  @override
  Widget build(BuildContext context) => GridView.builder(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
        gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            mainAxisSpacing: 12,
            crossAxisSpacing: 12,
            childAspectRatio: 1.7),
        itemCount: cat.generos.length,
        itemBuilder: (_, i) {
          final g = cat.generos[i];
          return InkWell(
            borderRadius: BorderRadius.circular(10),
            onTap: () => Navigator.push(context,
                MaterialPageRoute(builder: (_) => TelaGenero(cat, g))),
            child: Container(
              padding: const EdgeInsets.all(12),
              clipBehavior: Clip.antiAlias,
              decoration: BoxDecoration(
                  gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: gradienteDe(g.nome)),
                  borderRadius: BorderRadius.circular(10)),
              child: Stack(children: [
                Positioned(
                    right: -6,
                    bottom: -8,
                    child: Icon(iconeDe(g.nome), size: 56, color: Colors.white24)),
                Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(g.nome,
                          style: const TextStyle(
                              fontSize: 17, fontWeight: FontWeight.w700)),
                      const SizedBox(height: 2),
                      Text('${g.artistas} artistas',
                          style: const TextStyle(fontSize: 12)),
                    ]),
              ]),
            ),
          );
        },
      );
}
