// Acesso a arquivos do aparelho: celular usa arquivos; navegador (PWA) usa o
// Cache Storage; o stub so existe como padrao de compilacao.
export 'armazenamento_stub.dart'
    if (dart.library.io) 'armazenamento_io.dart'
    if (dart.library.js_interop) 'armazenamento_web.dart';
