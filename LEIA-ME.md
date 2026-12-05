# Modo Dormindo

App Android que responde automático no WhatsApp enquanto você dorme.
Botão grande de ATIVAR/DESATIVAR no app e um botão "Dormindo" na barra de configurações rápidas.

## Gerar o APK (sem PC)
1. Crie um repositório novo no GitHub e envie todos os arquivos desta pasta (incluindo a pasta `.github`).
2. Vá na aba **Actions** e espere o "Gerar APK" ficar verde (~3 min).
3. Vá em **Releases** e baixe o `ModoDormindo.apk`.

## Gerar o APK (com PC)
Abra a pasta no Android Studio e use Build > Build APK(s).

## Instalar e configurar
1. Abra o APK e permita instalar de fonte desconhecida.
2. Abra o app e toque em **"1º passo: liberar acesso às notificações"** e ative o Modo Dormindo.
   - Se aparecer "Configuração restrita" (Android 13+): vá em Configurações > Apps > Modo Dormindo > menu ⋮ > **Permitir configurações restritas**, e tente de novo.
3. Escreva sua mensagem e toque em **ATIVAR**.
4. (Opcional) Desative a otimização de bateria do app para o Android não matar ele de madrugada.

## Como funciona
- Usa o botão "Responder" da notificação do WhatsApp (funciona no WhatsApp e no WhatsApp Business).
- Cada conversa recebe só **uma** resposta por ativação (não fica spammando).
- Grupos são ignorados, a não ser que você marque "Responder grupos também".
- Só funciona se as notificações do WhatsApp estiverem ligadas e aparecendo.
