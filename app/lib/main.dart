import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:just_audio_background/just_audio_background.dart';
import 'package:permission_handler/permission_handler.dart';
import 'login.dart';
import 'splash.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await LoginService.i.prepararFirebase();
  // Servico de audio em primeiro plano: mantem a musica e a troca de faixa
  // funcionando com a tela apagada ou o app em segundo plano.
  // No navegador (PWA) nao ha servico em primeiro plano nem notificacao: toca direto.
  if (!kIsWeb) {
    await JustAudioBackground.init(
      androidNotificationChannelId: 'br.sonora2.audio',
      androidNotificationChannelName: 'Sonora',
      androidNotificationOngoing: true,
      // sem botoes de avancar/voltar 10s: o app nao usa e eles quebravam a
      // notificacao no Android 13+ (icone de CustomAction ausente)
      fastForwardInterval: Duration.zero,
      rewindInterval: Duration.zero,
    );
    // Android 13+: pede permissao para mostrar a notificacao de midia.
    try {
      await Permission.notification.request();
    } catch (_) {}
  }
  runApp(const SonoraApp());
}

class SonoraApp extends StatelessWidget {
  const SonoraApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Sonora',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          brightness: Brightness.dark,
          colorSchemeSeed: const Color(0xFF1DB954),
          useMaterial3: true,
          textTheme: GoogleFonts.interTextTheme(
              ThemeData(brightness: Brightness.dark).textTheme),
          scaffoldBackgroundColor: const Color(0xFF121212),
          appBarTheme: const AppBarTheme(
              backgroundColor: Color(0xFF121212),
              surfaceTintColor: Colors.transparent,
              elevation: 0),
          navigationBarTheme: const NavigationBarThemeData(
              backgroundColor: Color(0xFF181818),
              indicatorColor: Color(0xFF2A2A2A)),
          chipTheme: ChipThemeData(
              backgroundColor: const Color(0xFF1E1E1E),
              side: const BorderSide(color: Color(0xFF333333)),
              shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(20))),
          filledButtonTheme: FilledButtonThemeData(
              style: FilledButton.styleFrom(
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(24)))),
        ),
        home: const Splash(),
      );
}
