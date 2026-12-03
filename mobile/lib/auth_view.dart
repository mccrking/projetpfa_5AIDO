import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'actions.dart';
import 'controller.dart';
import 'design.dart';
import 'words.dart';

class AuthView extends StatefulWidget {
  final JournalController controller;
  final bool busy;
  final RunAction run;
  const AuthView({
    super.key,
    required this.controller,
    required this.busy,
    required this.run,
  });
  @override
  State<AuthView> createState() => _AuthViewState();
}

class _AuthViewState extends State<AuthView> {
  final form = GlobalKey<FormState>();
  final email = TextEditingController(),
      password = TextEditingController(),
      name = TextEditingController();
  bool register = false, hidden = true;
  String t(String key) => tr(widget.controller.language, key);
  @override
  void dispose() {
    email.dispose();
    password.dispose();
    name.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    if (!form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    await widget.run(() async {
      await widget.controller.authenticate(
        email.text.trim(),
        password.text,
        name.text.trim(),
        register,
      );
      if (mounted) password.clear();
      TextInput.finishAutofillContext(shouldSave: false);
    });
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) => SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        24,
        constraints.maxHeight > 750 ? 42 : 16,
        24,
        28,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 460),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AnimatedContainer(
                width: double.infinity,
                duration: MediaQuery.disableAnimationsOf(context)
                    ? Duration.zero
                    : const Duration(milliseconds: 370),
                padding: const EdgeInsets.all(24),
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: AlignmentDirectional.topStart,
                    end: AlignmentDirectional.bottomEnd,
                    colors: register ? moodGradients[3] : moodGradients[0],
                  ),
                  borderRadius: BorderRadius.circular(28),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      t('welcomeTitle'),
                      style: Theme.of(context).textTheme.headlineLarge
                          ?.copyWith(color: Colors.white),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      t('welcomeBody'),
                      style: const TextStyle(
                        color: Color(0xfff0ecfa),
                        fontSize: 15,
                        height: 1.6,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 18),
              Surface(
                child: Form(
                  key: form,
                  child: AutofillGroup(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        SegmentedButton<bool>(
                          showSelectedIcon: false,
                          segments: [
                            ButtonSegment(
                              value: false,
                              label: Text(t('loginMode')),
                            ),
                            ButtonSegment(
                              value: true,
                              label: Text(t('registerMode')),
                            ),
                          ],
                          selected: {register},
                          onSelectionChanged: widget.busy
                              ? null
                              : (values) => setState(() {
                                  register = values.single;
                                  form.currentState?.reset();
                                }),
                        ),
                        const SizedBox(height: 18),
                        Text(
                          t(register ? 'registerSubtitle' : 'loginSubtitle'),
                          style: const TextStyle(color: muted),
                        ),
                        const SizedBox(height: 20),
                        if (register) ...[
                          TextFormField(
                            key: const ValueKey('auth-name'),
                            controller: name,
                            maxLength: 80,
                            textCapitalization: TextCapitalization.words,
                            textInputAction: TextInputAction.next,
                            autofillHints: const [AutofillHints.givenName],
                            decoration: InputDecoration(
                              labelText: t('name'),
                              counterText: '',
                              prefixIcon: const Icon(Icons.person_outline),
                            ),
                            validator: (v) => v == null || v.trim().isEmpty
                                ? t('required')
                                : null,
                          ),
                          const SizedBox(height: 16),
                        ],
                        TextFormField(
                          key: const ValueKey('auth-email'),
                          controller: email,
                          keyboardType: TextInputType.emailAddress,
                          textInputAction: TextInputAction.next,
                          autocorrect: false,
                          autofillHints: const [AutofillHints.email],
                          decoration: InputDecoration(
                            labelText: t('email'),
                            prefixIcon: const Icon(Icons.alternate_email),
                          ),
                          validator: (value) {
                            final v = value?.trim() ?? '';
                            return RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
                                    .hasMatch(v)
                                ? null
                                : t('invalidEmail');
                          },
                        ),
                        const SizedBox(height: 16),
                        TextFormField(
                          key: const ValueKey('auth-password'),
                          controller: password,
                          obscureText: hidden,
                          enableSuggestions: false,
                          autocorrect: false,
                          textInputAction: TextInputAction.done,
                          onFieldSubmitted: widget.busy
                              ? null
                              : (_) => submit(),
                          decoration: InputDecoration(
                            labelText: t('passwordShort'),
                            helperText: register ? t('passwordHelp') : null,
                            helperMaxLines: 2,
                            prefixIcon: const Icon(Icons.lock_outline_rounded),
                            suffixIcon: IconButton(
                              tooltip: t(
                                hidden ? 'showPassword' : 'hidePassword',
                              ),
                              onPressed: () => setState(() => hidden = !hidden),
                              icon: Icon(
                                hidden
                                    ? Icons.visibility_outlined
                                    : Icons.visibility_off_outlined,
                              ),
                            ),
                          ),
                          validator: (value) {
                            if (value == null || value.isEmpty) {
                              return t('required');
                            }
                            return register && value.length < 10
                                ? t('passwordHelp')
                                : null;
                          },
                        ),
                        const SizedBox(height: 24),
                        FilledButton(
                          onPressed: widget.busy ? null : submit,
                          child: widget.busy
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : Text(t(register ? 'register' : 'login')),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 20),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.shield_outlined, color: ink, size: 21),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          t('privateByDefault'),
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          t('privateBrief'),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    ),
  );
}
