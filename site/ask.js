// "Ask a question" form under the home FAQ (EN and FR). Sends through Web3Forms, which mails the
// question to the maintainer; nothing is stored on this site. Texts come from the form's data-* attributes.
// Without JavaScript the form still posts to Web3Forms and lands on its own confirmation page.
{
  const form = document.getElementById('ask');
  if (form) {
    const btn = form.querySelector('button[type=submit]'), status = form.querySelector('.ask-status');
    const label = btn.textContent, d = form.dataset;
    const say = (text, kind) => { status.textContent = text; status.dataset.kind = kind || ''; };
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (form.botcheck.checked) return;
      btn.disabled = true; btn.textContent = d.sending; say('');
      try {
        const r = await fetch(form.action, {
          method: 'POST',
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: JSON.stringify(Object.fromEntries([...new FormData(form)].filter(([, v]) => String(v).trim())))
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.success) throw new Error(j.message || r.status);
        form.reset();
        say(d.ok, 'ok');
      } catch (err) {
        say(d.fail, 'err');
      } finally {
        btn.disabled = false; btn.textContent = label;
      }
    });
  }
}
