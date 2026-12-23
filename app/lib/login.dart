import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'catalogo.dart';
import 'config.dart';
import 'player.dart';
import 'shell.dart';
import 'telemetria.dart';
import 'widgets.dart';

/// ID do cliente "Web" do projeto Firebase (vem do google-services.json, client_type 3).
/// E um identificador publico; o login nativo do Google no Android precisa dele.
const String _googleWebClientId =
    '217223728481-ja3n6vt2l1sf29275mlckmt98ggthuhm.apps.googleusercontent.com';

/// Mude para true depois de ativar o provedor Microsoft no Firebase.
const bool loginMicrosoftAtivo = false;

/// Login do usuario (Firebase Auth) e sessao do Sonora.
///
/// O login do Firebase e trocado, no backend, por uma sessao propria de 30 dias
/// (POST /auth/sessao). A sessao vai em ?s= nas URLs de audio, porque a fila de
/// musicas e montada de uma vez e o token do Firebase vence em 1 hora.
/// A sessao fica guardada, entao o app abre e toca offline sem pedir login de novo.
class LoginService extends ChangeNotifier {
  LoginService._();
  static final LoginService i = LoginService._();

  static const _kSessao = 'sonora_sessao';
  static const _kExpira = 'sonora_sessao_expira';
  static const _kUsuario = 'sonora_usuario';
  static const _renovarQuandoFaltar = Duration(days: 23); // renova apos ~7 dias

  bool firebaseOk = false;
  String email = '';
  String nome = '';
  String plano = 'free';

  bool get logado => sessaoAtual.isNotEmpty;
  bool get premium => plano == 'premium';

  /// Configuracao publica do app web do Firebase (a chave de API do Firebase nao e secreta;
  /// quem protege os dados sao as regras do projeto e os dominios autorizados).
  static const _opcoesWeb = FirebaseOptions(
    apiKey: 'AIzaSyD4-3cn15JdAXPt741UGbNQX-Sr0op4rro',
    authDomain: 'sonora2.firebaseapp.com',
    projectId: 'sonora2',
    storageBucket: 'sonora2.firebasestorage.app',
    messagingSenderId: '217223728481',
    appId: '1:217223728481:web:90a09b56ba491a15640920',
  );

  /// Chamado no main(). No navegador (PWA) usa a configuracao web acima.
  Future<void> prepararFirebase() async {
    try {
      await Firebase.initializeApp(options: kIsWeb ? _opcoesWeb : null);
      firebaseOk = true;
    } catch (_) {
      firebaseOk = false;
    }
  }

  /// Devolve true se ja ha uma sessao valida (guardada ou renovada agora).
  Future<bool> iniciar() async {
    final sp = await SharedPreferences.getInstance();
    final s = sp.getString(_kSessao) ?? '';
    final exp = sp.getInt(_kExpira) ?? 0;
    final agora = DateTime.now().millisecondsSinceEpoch;
    if (s.isNotEmpty && exp > agora) {
      sessaoAtual = s;
      _lerUsuario(sp.getString(_kUsuario));
      notifyListeners();
      unawaited(_atualizar(exp - agora < _renovarQuandoFaltar.inMilliseconds));
      return true;
    }
    // sessao vencida ou inexistente: se o Firebase ainda lembra do usuario, renova
    final u = await _usuarioFirebase();
    if (u != null && (u.emailVerified || _provedorSemSenha(u))) {
      if (await _trocarPorSessao(u) == null) return true;
    }
    return false;
  }

  Future<User?> _usuarioFirebase() async {
    if (!firebaseOk) return null;
    try {
      final a = FirebaseAuth.instance;
      return a.currentUser ??
          await a.authStateChanges().first.timeout(const Duration(seconds: 3),
              onTimeout: () => null);
    } catch (_) {
      return null;
    }
  }

  bool _provedorSemSenha(User u) =>
      u.providerData.every((p) => p.providerId != 'password');

  void _lerUsuario(String? txt) {
    if (txt == null) return;
    try {
      final j = jsonDecode(txt) as Map<String, dynamic>;
      email = j['email'] as String? ?? '';
      nome = j['nome'] as String? ?? '';
      plano = j['plano'] as String? ?? 'free';
    } catch (_) {}
  }

  Future<void> _guardar(
      String sessao, int expiraEm, Map<String, dynamic> usuario) async {
    sessaoAtual = sessao;
    final sp = await SharedPreferences.getInstance();
    await sp.setString(_kSessao, sessao);
    await sp.setInt(_kExpira, expiraEm);
    await sp.setString(_kUsuario, jsonEncode(usuario));
    _lerUsuario(jsonEncode(usuario));
    notifyListeners();
  }

  Future<void> _limpar() async {
    sessaoAtual = '';
    email = '';
    nome = '';
    plano = 'free';
    final sp = await SharedPreferences.getInstance();
    await sp.remove(_kSessao);
    await sp.remove(_kExpira);
    await sp.remove(_kUsuario);
    notifyListeners();
  }

  /// Em segundo plano: renova a sessao (se estiver perto de vencer) ou so
  /// atualiza o plano. Sem internet, nada acontece e a sessao guardada continua valendo.
  Future<void> _atualizar(bool renovar) async {
    try {
      if (renovar) {
        final u = await _usuarioFirebase();
        if (u != null && await _trocarPorSessao(u) == null) return;
      }
      final r = await http
          .get(Uri.parse(
              '$urlBackend/auth/eu?s=${Uri.encodeQueryComponent(sessaoAtual)}'))
          .timeout(const Duration(seconds: 15));
      if (r.statusCode == 401 || r.statusCode == 403) {
        // sessao invalida (ou conta bloqueada): na proxima abertura pede login
        await _limpar();
        return;
      }
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      if (j['ok'] == true) {
        final sp = await SharedPreferences.getInstance();
        await sp.setString(_kUsuario, jsonEncode(j['usuario']));
        _lerUsuario(jsonEncode(j['usuario']));
        notifyListeners();
      }
    } catch (_) {}
  }

  /// Troca o login do Firebase por uma sessao do Sonora.
  /// Devolve null se deu certo, ou um codigo de erro.
  Future<String?> _trocarPorSessao(User u) async {
    try {
      final token = await u.getIdToken(true);
      final r = await http
          .post(Uri.parse('$urlBackend/auth/sessao'),
              headers: {'Content-Type': 'application/json'},
              body: jsonEncode({'idToken': token}))
          .timeout(const Duration(seconds: 25));
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      if (r.statusCode == 200 && j['ok'] == true) {
        await _guardar(j['sessao'] as String, (j['expiraEm'] as num).toInt(),
            j['usuario'] as Map<String, dynamic>);
        return null;
      }
      return (j['erro'] as String?) ?? 'erro_${r.statusCode}';
    } catch (_) {
      return 'sem_conexao';
    }
  }

  Future<String?> _comProvedor(AuthProvider p) async {
    if (!firebaseOk) return 'firebase_indisponivel';
    try {
      final a = FirebaseAuth.instance;
      final c = kIsWeb
          ? await a.signInWithPopup(p)
          : await a.signInWithProvider(p);
      return await _trocarPorSessao(c.user!);
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  bool _googleIniciado = false;

  /// No Android usa o login nativo do Google (o fluxo pelo navegador falha em
  /// alguns celulares). No navegador (PWA) usa a janela do Firebase.
  Future<String?> entrarGoogle() async {
    if (kIsWeb) return _comProvedor(GoogleAuthProvider());
    if (!firebaseOk) return 'firebase_indisponivel';
    try {
      if (!_googleIniciado) {
        await GoogleSignIn.instance.initialize(serverClientId: _googleWebClientId);
        _googleIniciado = true;
      }
      final conta = await GoogleSignIn.instance.authenticate();
      final idToken = conta.authentication.idToken;
      if (idToken == null) return 'erro';
      final c = await FirebaseAuth.instance
          .signInWithCredential(GoogleAuthProvider.credential(idToken: idToken));
      return await _trocarPorSessao(c.user!);
    } on GoogleSignInException catch (e) {
      return e.code == GoogleSignInExceptionCode.canceled
          ? 'canceled'
          : 'google_${e.code.name}';
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  Future<String?> entrarMicrosoft() => _comProvedor(MicrosoftAuthProvider());

  Future<String?> entrarEmail(String email, String senha) async {
    if (!firebaseOk) return 'firebase_indisponivel';
    try {
      final c = await FirebaseAuth.instance
          .signInWithEmailAndPassword(email: email.trim(), password: senha);
      final u = c.user!;
      await u.reload();
      if (!(FirebaseAuth.instance.currentUser?.emailVerified ?? false)) {
        return 'email_nao_confirmado';
      }
      return await _trocarPorSessao(FirebaseAuth.instance.currentUser!);
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  /// Cria a conta e manda o e-mail de confirmacao. Devolve 'email_nao_confirmado'
  /// quando deu certo (a conta so entra depois de confirmar).
  Future<String?> criarConta(String email, String senha) async {
    if (!firebaseOk) return 'firebase_indisponivel';
    try {
      final c = await FirebaseAuth.instance.createUserWithEmailAndPassword(
          email: email.trim(), password: senha);
      await c.user!.sendEmailVerification();
      return 'email_nao_confirmado';
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  Future<String?> reenviarConfirmacao() async {
    try {
      await FirebaseAuth.instance.currentUser?.sendEmailVerification();
      return null;
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  /// "Ja confirmei": recarrega o usuario e, se confirmou, abre a sessao.
  Future<String?> jaConfirmei() async {
    try {
      final u = FirebaseAuth.instance.currentUser;
      if (u == null) return 'erro';
      await u.reload();
      final novo = FirebaseAuth.instance.currentUser!;
      if (!novo.emailVerified) return 'email_nao_confirmado';
      return await _trocarPorSessao(novo);
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  Future<String?> recuperarSenha(String email) async {
    if (!firebaseOk) return 'firebase_indisponivel';
    try {
      await FirebaseAuth.instance.sendPasswordResetEmail(email: email.trim());
      return null;
    } on FirebaseAuthException catch (e) {
      return e.code;
    } catch (_) {
      return 'erro';
    }
  }

  Future<void> sair() async {
    await _limpar();
    try {
      if (firebaseOk) await FirebaseAuth.instance.signOut();
    } catch (_) {}
    try {
      if (!kIsWeb && _googleIniciado) await GoogleSignIn.instance.signOut();
    } catch (_) {}
  }

  /// Baixar para ouvir offline e do plano Premium. Mostra o aviso e devolve false se nao for.
  bool avisarSePrecisaPremium(BuildContext context) {
    if (premium) return true;
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text(
            'Baixar para ouvir offline é um recurso Premium. Fale com o administrador para ativar.')));
    return false;
  }
}

String _textoErro(String c) => switch (c) {
      'email_nao_confirmado' =>
        'Confirme seu e-mail: enviamos um link para a sua caixa de entrada (veja também o spam).',
      'conta_bloqueada' => 'Esta conta está bloqueada. Fale com o administrador.',
      'sem_conexao' || 'network-request-failed' =>
        'Sem conexão. Conecte-se à internet e tente de novo.',
      'invalid-email' => 'E-mail inválido.',
      'user-not-found' || 'wrong-password' || 'invalid-credential' =>
        'E-mail ou senha incorretos.',
      'email-already-in-use' =>
        'Já existe uma conta com esse e-mail. Toque em "Entrar".',
      'weak-password' => 'Senha fraca: use pelo menos 6 caracteres.',
      'too-many-requests' => 'Muitas tentativas. Aguarde alguns minutos.',
      'firebase_indisponivel' => 'Login indisponível neste dispositivo.',
      'web-context-canceled' ||
      'canceled' ||
      'popup-closed-by-user' ||
      'cancelled-popup-request' =>
        '',
      _ => 'Não foi possível entrar ($c).',
    };

enum _Modo { entrar, criar, confirmar }

/// Sorteia artistas com foto para o mosaico da tela de entrada. Muda a cada
/// abertura: pega entre os mais cheios de musicas, mistura e limita 3 por genero.
List<ArtistaResumo> _sortearMosaico(Catalogo cat, {int quantos = 16}) {
  final comFoto = cat.artistas.where((a) => a.foto != null).toList()
    ..sort((a, b) => b.faixas.compareTo(a.faixas));
  final origem = comFoto.length >= quantos ? comFoto : cat.artistas.toList();
  final base = origem.take(100).toList()..shuffle(math.Random());
  final porGenero = <String, int>{};
  final r = <ArtistaResumo>[];
  for (final a in base) {
    final n = porGenero[a.genero] ?? 0;
    if (n >= 3) continue;
    porGenero[a.genero] = n + 1;
    r.add(a);
    if (r.length == quantos) break;
  }
  // se o limite por genero deixou faltando, completa com o que sobrou
  for (final a in base) {
    if (r.length >= quantos) break;
    if (!r.contains(a)) r.add(a);
  }
  return r;
}

/// Mosaico inclinado com as fotos dos artistas, que some no fundo escuro.
class _Mosaico extends StatelessWidget {
  final List<ArtistaResumo> artistas;
  final double altura;
  const _Mosaico(this.artistas, this.altura);

  @override
  Widget build(BuildContext context) {
    final larg = MediaQuery.sizeOf(context).width;
    final lado = larg * 1.5;
    const folga = 12.0;
    final tile = (lado - 3 * folga) / 4 - 0.5; // folga evita quebrar a linha por arredondamento
    return SizedBox(
      height: altura,
      width: double.infinity,
      child: Stack(clipBehavior: Clip.hardEdge, children: [
        Positioned(
          left: -larg * 0.25,
          top: -altura * 0.12,
          width: lado,
          height: altura * 1.7,
          child: Transform.rotate(
            angle: -0.21,
            child: Wrap(spacing: folga, runSpacing: folga, children: [
              for (final a in artistas)
                capa(a.nome, tamanho: tile, quadrada: true, foto: a.foto),
            ]),
          ),
        ),
        const Positioned.fill(
          child: DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color(0x26121212), Color(0x8C121212), Color(0xFF121212)],
                stops: [0.0, 0.6, 1.0],
              ),
            ),
          ),
        ),
      ]),
    );
  }
}

/// Tela de entrada: primeiro as boas-vindas (mosaico de artistas, Google e
/// e-mail); ao tocar em e-mail ou criar conta abre o formulario.
class TelaLogin extends StatefulWidget {
  final Catalogo catalogo;
  const TelaLogin(this.catalogo, {super.key});
  @override
  State<TelaLogin> createState() => _TelaLoginState();
}

class _TelaLoginState extends State<TelaLogin> {
  final _email = TextEditingController();
  final _senha = TextEditingController();
  _Modo _modo = _Modo.entrar;
  bool _ocupado = false;
  bool _verSenha = false;
  bool _formAberto = false;
  String _aviso = '';
  late final List<ArtistaResumo> _mosaico = _sortearMosaico(widget.catalogo);

  @override
  void dispose() {
    _email.dispose();
    _senha.dispose();
    super.dispose();
  }

  void _entrou() {
    TelemetriaService.i.iniciar();
    Navigator.pushReplacement(
        context, MaterialPageRoute(builder: (_) => Shell(widget.catalogo)));
  }

  Future<void> _rodar(Future<String?> Function() acao) async {
    setState(() {
      _ocupado = true;
      _aviso = '';
    });
    final erro = await acao();
    if (!mounted) return;
    if (erro == null) {
      _entrou();
      return;
    }
    setState(() {
      _ocupado = false;
      if (erro == 'email_nao_confirmado') {
        _modo = _Modo.confirmar;
        _formAberto = true;
      }
      _aviso = _textoErro(erro);
    });
  }

  Future<void> _esqueci() async {
    if (_email.text.trim().isEmpty) {
      setState(() => _aviso = 'Digite seu e-mail acima e toque em "Esqueci a senha".');
      return;
    }
    setState(() => _ocupado = true);
    final erro = await LoginService.i.recuperarSenha(_email.text);
    if (!mounted) return;
    setState(() {
      _ocupado = false;
      _aviso = erro == null
          ? 'Enviamos um link para redefinir a senha no seu e-mail.'
          : _textoErro(erro);
    });
  }

  InputDecoration _campo(String dica, {Widget? fim}) => InputDecoration(
        hintText: dica,
        filled: true,
        fillColor: const Color(0xFF262626),
        suffixIcon: fim,
        border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
      );

  Widget _marca(double lado, double raio, {IconData icone = Icons.graphic_eq}) =>
      Container(
        width: lado,
        height: lado,
        decoration: BoxDecoration(
            gradient: const LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0xFF5DF08F), verde]),
            borderRadius: BorderRadius.circular(raio),
            boxShadow: const [
              BoxShadow(
                  color: Color(0x661DB954), blurRadius: 32, offset: Offset(0, 10))
            ]),
        child: Icon(icone, size: lado * 0.52, color: Colors.black87),
      );

  Widget _giroOcupado() => const SizedBox(
      width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2));

  Widget _avisoTexto() => _aviso.isEmpty
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Text(_aviso,
              textAlign: TextAlign.center,
              style: const TextStyle(color: Color(0xFFFFB74D), fontSize: 13)),
        );

  @override
  Widget build(BuildContext context) {
    final boasVindas = !_formAberto && _modo != _Modo.confirmar;
    return Scaffold(
      body: AnimatedSwitcher(
        duration: const Duration(milliseconds: 280),
        child: boasVindas
            ? KeyedSubtree(key: const ValueKey('boas-vindas'), child: _boasVindas())
            : KeyedSubtree(key: const ValueKey('formulario'), child: _formulario()),
      ),
    );
  }

  Widget _boasVindas() {
    return LayoutBuilder(builder: (context, c) {
      final altura = c.maxHeight * 0.55;
      return Stack(children: [
        Positioned(
            left: 0,
            right: 0,
            top: 0,
            child: _Mosaico(_mosaico, altura)),
        Positioned(
          left: 0,
          right: 0,
          top: altura * 0.30,
          child: Column(children: [
            _marca(72, 22),
            const SizedBox(height: 14),
            const Text('Sonora',
                style: TextStyle(
                    fontSize: 38,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -1,
                    shadows: [Shadow(color: Color(0xB3000000), blurRadius: 18)])),
          ]),
        ),
        Positioned(
          left: 0,
          right: 0,
          bottom: 0,
          child: SafeArea(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(28, 0, 28, 24),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const Text('Milhares de músicas.\nUma conta só.',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                            fontSize: 28,
                            height: 1.2,
                            fontWeight: FontWeight.w700,
                            letterSpacing: -0.4)),
                    const SizedBox(height: 22),
                    FilledButton.icon(
                      style: FilledButton.styleFrom(
                          backgroundColor: Colors.white,
                          foregroundColor: const Color(0xFF121212),
                          minimumSize: const Size.fromHeight(54),
                          shape: const StadiumBorder()),
                      onPressed: _ocupado
                          ? null
                          : () => _rodar(LoginService.i.entrarGoogle),
                      icon: _ocupado
                          ? _giroOcupado()
                          : const Icon(Icons.g_mobiledata, size: 30),
                      label: const Text('Continuar com Google',
                          style: TextStyle(fontWeight: FontWeight.w600)),
                    ),
                    const SizedBox(height: 12),
                    OutlinedButton(
                      style: OutlinedButton.styleFrom(
                          foregroundColor: Colors.white,
                          side: const BorderSide(color: Color(0xFF5A5A5A)),
                          minimumSize: const Size.fromHeight(54),
                          shape: const StadiumBorder()),
                      onPressed: _ocupado
                          ? null
                          : () => setState(() {
                                _formAberto = true;
                                _modo = _Modo.entrar;
                                _aviso = '';
                              }),
                      child: const Text('Entrar com e-mail',
                          style: TextStyle(fontWeight: FontWeight.w600)),
                    ),
                    _avisoTexto(),
                    const SizedBox(height: 6),
                    Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                      const Text('Primeira vez aqui?',
                          style: TextStyle(color: cinzaTexto)),
                      TextButton(
                          onPressed: _ocupado
                              ? null
                              : () => setState(() {
                                    _formAberto = true;
                                    _modo = _Modo.criar;
                                    _aviso = '';
                                  }),
                          child: const Text('Criar conta',
                              style: TextStyle(fontWeight: FontWeight.w600))),
                    ]),
                  ]),
                ),
              ),
            ),
          ),
        ),
      ]);
    });
  }

  Widget _formulario() {
    final confirmar = _modo == _Modo.confirmar;
    final criar = _modo == _Modo.criar;
    return Stack(children: [
      const Positioned.fill(
        child: DecoratedBox(
          decoration: BoxDecoration(
            gradient: RadialGradient(
              center: Alignment(0, -0.7),
              radius: 0.95,
              colors: [Color(0x611DB954), Color(0x001DB954)],
            ),
          ),
        ),
      ),
      SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 56, 24, 24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                _marca(64, 20,
                    icone: confirmar
                        ? Icons.mark_email_unread_outlined
                        : Icons.graphic_eq),
                const SizedBox(height: 16),
                Text(
                    confirmar
                        ? 'Confirme seu e-mail'
                        : criar
                            ? 'Criar conta'
                            : 'Bem-vindo de volta',
                    style: const TextStyle(
                        fontSize: 28,
                        fontWeight: FontWeight.w700,
                        letterSpacing: -0.4)),
                const SizedBox(height: 10),
                Text(
                    confirmar
                        ? 'Abra o link que enviamos para ${_email.text.trim()} e depois toque em "Já confirmei".'
                        : criar
                            ? 'Crie sua conta para ouvir.'
                            : 'Entre para continuar ouvindo.',
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: cinzaTexto)),
                const SizedBox(height: 24),
                if (!confirmar) ...[
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                        color: const Color(0x0FFFFFFF),
                        borderRadius: BorderRadius.circular(24),
                        border: Border.all(color: const Color(0x1FFFFFFF))),
                    child: Column(children: [
                      TextField(
                        controller: _email,
                        keyboardType: TextInputType.emailAddress,
                        autocorrect: false,
                        decoration: _campo('E-mail'),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _senha,
                        obscureText: !_verSenha,
                        decoration: _campo('Senha',
                            fim: IconButton(
                                icon: Icon(_verSenha
                                    ? Icons.visibility_off
                                    : Icons.visibility),
                                onPressed: () =>
                                    setState(() => _verSenha = !_verSenha))),
                      ),
                      const SizedBox(height: 16),
                      FilledButton(
                        style: FilledButton.styleFrom(
                            backgroundColor: verde,
                            foregroundColor: Colors.black,
                            minimumSize: const Size.fromHeight(52),
                            shape: const StadiumBorder()),
                        onPressed: _ocupado
                            ? null
                            : () => _rodar(() => criar
                                ? LoginService.i.criarConta(_email.text, _senha.text)
                                : LoginService.i
                                    .entrarEmail(_email.text, _senha.text)),
                        child: _ocupado
                            ? _giroOcupado()
                            : Text(criar ? 'Criar conta' : 'Entrar',
                                style:
                                    const TextStyle(fontWeight: FontWeight.w700)),
                      ),
                      if (!criar) ...[
                        const SizedBox(height: 4),
                        TextButton(
                            onPressed: _ocupado ? null : _esqueci,
                            child: const Text('Esqueci a senha')),
                      ],
                    ]),
                  ),
                  const SizedBox(height: 18),
                  const Text('ou',
                      style: TextStyle(color: cinzaTexto, fontSize: 13)),
                  const SizedBox(height: 14),
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                        foregroundColor: Colors.white,
                        side: const BorderSide(color: Color(0xFF4A4A4A)),
                        minimumSize: const Size.fromHeight(52),
                        shape: const StadiumBorder()),
                    onPressed: _ocupado
                        ? null
                        : () => _rodar(LoginService.i.entrarGoogle),
                    icon: const Icon(Icons.g_mobiledata, size: 30),
                    label: const Text('Continuar com Google'),
                  ),
                  if (loginMicrosoftAtivo) ...[
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      style: OutlinedButton.styleFrom(
                          foregroundColor: Colors.white,
                          side: const BorderSide(color: Color(0xFF4A4A4A)),
                          minimumSize: const Size.fromHeight(52),
                          shape: const StadiumBorder()),
                      onPressed: _ocupado
                          ? null
                          : () => _rodar(LoginService.i.entrarMicrosoft),
                      icon: const Icon(Icons.window, size: 20),
                      label: const Text('Continuar com Microsoft / Hotmail'),
                    ),
                  ],
                  const SizedBox(height: 8),
                  TextButton(
                      onPressed: _ocupado
                          ? null
                          : () => setState(() {
                                _modo = criar ? _Modo.entrar : _Modo.criar;
                                _aviso = '';
                              }),
                      child: Text(criar ? 'Já tenho conta' : 'Criar conta')),
                ] else ...[
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                        backgroundColor: verde,
                        foregroundColor: Colors.black,
                        minimumSize: const Size.fromHeight(52),
                        shape: const StadiumBorder()),
                    onPressed:
                        _ocupado ? null : () => _rodar(LoginService.i.jaConfirmei),
                    icon: _ocupado ? _giroOcupado() : const Icon(Icons.check),
                    label: const Text('Já confirmei'),
                  ),
                  const SizedBox(height: 6),
                  TextButton(
                      onPressed: _ocupado
                          ? null
                          : () async {
                              final e = await LoginService.i.reenviarConfirmacao();
                              if (!mounted) return;
                              setState(() => _aviso = e == null
                                  ? 'E-mail reenviado.'
                                  : _textoErro(e));
                            },
                      child: const Text('Reenviar e-mail')),
                  TextButton(
                      onPressed: _ocupado
                          ? null
                          : () async {
                              await LoginService.i.sair();
                              if (!mounted) return;
                              setState(() {
                                _modo = _Modo.entrar;
                                _aviso = '';
                              });
                            },
                      child: const Text('Usar outro e-mail')),
                ],
                _avisoTexto(),
              ]),
            ),
          ),
        ),
      ),
      if (!confirmar)
        SafeArea(
          child: Align(
            alignment: Alignment.topLeft,
            child: Padding(
              padding: const EdgeInsets.all(4),
              child: IconButton(
                  tooltip: 'Voltar',
                  icon: const Icon(Icons.arrow_back),
                  onPressed: _ocupado
                      ? null
                      : () => setState(() {
                            _formAberto = false;
                            _modo = _Modo.entrar;
                            _aviso = '';
                          })),
            ),
          ),
        ),
    ]);
  }
}

/// Mostra a conta (e-mail e plano) e o botao Sair.
void abrirConta(BuildContext context, Catalogo cat) {
  final l = LoginService.i;
  showModalBottomSheet<void>(
    context: context,
    builder: (ctx) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.account_circle, size: 48, color: verde),
          const SizedBox(height: 8),
          if (l.nome.isNotEmpty)
            Text(l.nome,
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          Text(l.email.isEmpty ? 'Sem e-mail' : l.email,
              style: const TextStyle(color: cinzaTexto)),
          const SizedBox(height: 10),
          Chip(
              label: Text(l.premium ? 'Plano Premium' : 'Plano gratuito'),
              avatar: Icon(l.premium ? Icons.star : Icons.star_border, size: 18)),
          if (!l.premium)
            const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text('O download para ouvir offline é do plano Premium.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: cinzaTexto, fontSize: 12)),
            ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () async {
              final nav = Navigator.of(context);
              Navigator.pop(ctx);
              await PlayerService.instancia.pararTudo();
              await l.sair();
              nav.pushAndRemoveUntil(
                  MaterialPageRoute(builder: (_) => TelaLogin(cat)), (_) => false);
            },
            icon: const Icon(Icons.logout),
            label: const Text('Sair da conta'),
          ),
        ]),
      ),
    ),
  );
}
