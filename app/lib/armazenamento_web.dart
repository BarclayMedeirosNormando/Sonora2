import 'dart:js_interop';
import 'dart:js_interop_unsafe';
import 'package:web/web.dart' as web;

// Downloads offline no navegador (PWA): as musicas ficam no Cache Storage do
// proprio navegador e tocam por um endereco blob:. No iPhone, instale o app na
// Tela de Inicio: assim o iOS nao apaga os dados por falta de uso.

const bool suportaDownload = true;

const _nomeCache = 'sonora-musicas-v1';
final Map<String, String> _urls = {};

String _chave(String caminho) => '/sonora-local/$caminho';

Future<web.Cache> _cache() => web.window.caches.open(_nomeCache).toDart;

Future<String> pastaDownloads() async => 'musicas';

Future<bool> arquivoExiste(String caminho) async {
  try {
    final c = await _cache();
    final r = await c.match(_chave(caminho).toJS).toDart;
    return r != null;
  } catch (_) {
    return false;
  }
}

/// Endereco blob: para tocar a musica guardada (null se nao existir).
Future<String?> urlLocal(String caminho) async {
  final antigo = _urls[caminho];
  if (antigo != null) return antigo;
  try {
    final c = await _cache();
    final r = await c.match(_chave(caminho).toJS).toDart;
    if (r == null) return null;
    final blob = await r.blob().toDart;
    final u = web.URL.createObjectURL(blob);
    _urls[caminho] = u;
    return u;
  } catch (_) {
    return null;
  }
}

Future<void> apagarArquivo(String caminho) async {
  try {
    final u = _urls.remove(caminho);
    if (u != null) web.URL.revokeObjectURL(u);
    final c = await _cache();
    await c.delete(_chave(caminho).toJS).toDart;
  } catch (_) {}
}

/// Baixa [url] e guarda no Cache Storage sob [destino]. So grava no fim, para
/// nunca deixar uma musica pela metade. Devolve o tamanho em bytes.
Future<int> baixarArquivo(
  String url,
  String destino, {
  required void Function(int recebidos, int? total) aoProgresso,
  required bool Function() cancelado,
}) async {
  try {
    // pede ao navegador para nao apagar os dados do app (ignora se negar)
    web.window.navigator.storage.persist();
  } catch (_) {}
  final resp = await web.window.fetch(url.toJS).toDart;
  if (!resp.ok) {
    var detalhe = '';
    try {
      detalhe = (await resp.text().toDart).toDart;
    } catch (_) {}
    if (resp.status == 429 && detalhe.contains('limite_diario')) {
      throw 'Limite diario atingido';
    }
    throw 'Erro HTTP ${resp.status}';
  }
  final tipo = resp.headers.get('content-type') ?? '';
  if (tipo.contains('text/html')) {
    throw 'O servidor devolveu uma pagina em vez do audio';
  }
  final totalTxt = resp.headers.get('content-length');
  final total = totalTxt == null ? null : int.tryParse(totalTxt);
  final corpo = resp.body;
  if (corpo == null) throw 'resposta sem conteudo';
  final leitor = corpo.getReader();
  final pedacos = <JSAny>[];
  var recebidos = 0;
  while (true) {
    if (cancelado()) {
      try {
        leitor.callMethod<JSPromise>('cancel'.toJS);
      } catch (_) {}
      throw 'cancelado';
    }
    final r = await leitor.callMethod<JSPromise<JSObject>>('read'.toJS).toDart;
    if ((r.getProperty<JSBoolean>('done'.toJS)).toDart) break;
    final v = r.getProperty<JSUint8Array>('value'.toJS);
    pedacos.add(v);
    recebidos += v.toDart.length;
    aoProgresso(recebidos, total);
  }
  if (recebidos == 0) throw 'arquivo vazio';
  final blob = web.Blob(pedacos.toJS, web.BlobPropertyBag(type: 'audio/mpeg'));
  final c = await _cache();
  await c.put(_chave(destino).toJS, web.Response(blob)).toDart;
  // se havia uma versao antiga tocando, solta o endereco dela
  final velho = _urls.remove(destino);
  if (velho != null) web.URL.revokeObjectURL(velho);
  return recebidos;
}
