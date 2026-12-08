const main = document.querySelector('#main');
const account = document.querySelector('#account');
const notice = document.querySelector('#notice');
const palette = {
  '#FFCFD8': '연분홍', '#FFA6CA': '딸기우유', '#FF1695': '핫핑크',
  '#FF9CB4': '장밋빛', '#F47EAB': '분홍', '#DA4F8E': '진분홍',
  '#AEE8D2': '민트', '#ACD8FF': '하늘색', '#D4BFFF': '라벤더',
  '#FFE38F': '버터 옐로', '#FFBA96': '살구색', '#CDE79D': '연두',
};
const days = Array.from({length: 10}, (_, index) => {
  const day = index + 8;
  return {key: '2026-12-' + String(day).padStart(2, '0'), label: '12/' + day,
    weekday: '화수목금토일월'[index % 7]};
});
let state;
let selected = days[0].key;
let signup = false;
let noticeTimer;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => (
    {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]
  ));
}

async function api(path, data, file) {
  const options = data === undefined && !file ? {} : {
    method: 'POST',
    headers: file ? {'X-Filename': encodeURIComponent(file.name)} : {'Content-Type': 'application/json'},
    body: file || JSON.stringify(data),
  };
  const response = await fetch('/api/' + path, options);
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error);
    error.status = response.status;
    throw error;
  }
  return result;
}

function tell(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  noticeTimer = setTimeout(() => { notice.textContent = ''; }, 4500);
}

async function refresh() {
  try {
    state = await api('state');
  } catch (error) {
    if (error.status !== 401) throw error;
    state = null;
  }
  render();
}

function render() {
  document.documentElement.style.setProperty('--accent', state?.color || '#FFCFD8');
  account.innerHTML = state ? '<span>' + escapeHtml(state.name) +
    '</span><button type="button" data-action="logout">로그아웃</button>' : '';
  if (!state) {
    main.innerHTML = `<section class="auth"><div class="card">
      <h1>${signup ? '회원가입' : '로그인'}</h1>
      <p class="muted">2026년 12월 8일 ~ 17일 시험 기간</p>
      <form data-form="auth">
        <label>아이디<input name="name" required pattern="[A-Za-z0-9_]{3,24}" title="영문·숫자·밑줄 3~24자" autocomplete="username"></label>
        <label>비밀번호<input name="password" type="password" minlength="8" maxlength="128" required autocomplete="${signup ? 'new-password' : 'current-password'}"></label>
        <button class="primary">${signup ? '가입하고 시작하기' : '로그인'}</button>
      </form>
      <button class="switch" data-action="auth-mode">${signup ? '이미 계정이 있어요' : '회원가입'}</button>
    </div></section>`;
    return;
  }
  const subject = state.subjects.find(item => location.hash === '#subject-' + item.id);
  if (subject) {
    const files = state.files.filter(file => file.subject === subject.id);
    main.innerHTML = `<a class="back" href="#planner">시험 일정으로 돌아가기</a>
      <section class="hero"><h1>${escapeHtml(subject.name)}</h1></section>
      <div class="layout">
        <section class="card"><h2>공부 노트</h2>
          <form data-form="note" data-id="${subject.id}">
            <textarea name="note" aria-label="공부 노트" maxlength="50000" placeholder="공부한 내용을 적어보세요.">${escapeHtml(subject.note)}</textarea>
            <button class="primary">노트 저장</button>
          </form>
        </section>
        <section class="card"><h2>공부 자료</h2>
          <form class="file-form" data-form="upload" data-id="${subject.id}">
            <input type="file" name="file" aria-label="공부 자료 선택" required>
            <small>파일당 최대 20MB</small>
            <button class="primary">자료 올리기</button>
          </form>
          ${files.length ? '<ul class="rows">' + files.map(file =>
            `<li><a href="/api/files/${file.id}" download>${escapeHtml(file.name)}</a>
              <button type="button" data-action="delete-file" data-id="${file.id}">삭제</button></li>`).join('') + '</ul>'
            : '<p class="muted empty">올린 자료가 없습니다.</p>'}
        </section>
      </div>`;
    return;
  }
  const day = days.find(item => item.key === selected);
  const tasks = state.tasks.filter(task => task.day === selected);
  main.innerHTML = `<section class="hero">
      <div><h1>기말고사 플래너</h1><p>2026년 12월 8일 ~ 17일</p></div>
      <div><strong>내 페이지 색상</strong><div class="swatches" role="group" aria-label="내 페이지 색상">
        ${Object.entries(palette).map(([color, name]) => `<button class="swatch" style="background:${color}" title="${name}" aria-label="${name}" aria-pressed="${color === state.color}" data-action="color" data-id="${color}"></button>`).join('')}
      </div></div>
    </section>
    <section class="card"><h2>시험 일정</h2><div class="calendar" role="group" aria-label="시험 기간 날짜">
      ${days.map(item => `<button class="day" data-action="day" data-id="${item.key}" aria-pressed="${selected === item.key}">
        <strong>${item.label}</strong><small>${item.weekday}</small></button>`).join('')}
    </div></section>
    <div class="layout">
      <section class="card"><h2>${day.label} (${day.weekday}) 할 일 · ${tasks.filter(task => task.done).length}/${tasks.length} 완료</h2>
        <form class="inline" data-form="task">
          <input name="title" aria-label="할 일" placeholder="할 일 추가" maxlength="120" required>
          <button class="primary">추가</button>
        </form>
        ${tasks.length ? '<ul class="rows">' + tasks.map(task => `<li>
          <label class="${task.done ? 'done' : ''}"><input type="checkbox" data-task="${task.id}" ${task.done ? 'checked' : ''}>${escapeHtml(task.title)}</label>
          <button type="button" data-action="delete-task" data-id="${task.id}">삭제</button></li>`).join('') + '</ul>'
          : '<p class="muted empty">이 날짜에 등록한 할 일이 없습니다.</p>'}
      </section>
      <section class="card"><h2>내 과목</h2>
        <form class="inline" data-form="subject">
          <input name="name" aria-label="과목 이름" placeholder="과목 이름" maxlength="120" required>
          <button class="primary">추가</button>
        </form>
        ${state.subjects.length ? '<ul class="rows">' + state.subjects.map(item =>
          `<li><a href="#subject-${item.id}">${escapeHtml(item.name)}</a>
            <button type="button" data-action="delete-subject" data-id="${item.id}" aria-label="${escapeHtml(item.name)} 삭제">삭제</button></li>`).join('') + '</ul>'
          : '<p class="muted empty">과목을 추가하면 자료와 노트를 기록할 수 있어요.</p>'}
      </section>
    </div>`;
}

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  const button = form.querySelector('button');
  button.disabled = true;
  try {
    switch (form.dataset.form) {
      case 'auth':
        await api(signup ? 'signup' : 'login', data);
        location.hash = '#planner';
        break;
      case 'task':
        await api('tasks', {day: selected, title: data.title});
        break;
      case 'subject': {
        const subject = await api('subjects', data);
        location.hash = '#subject-' + subject.id;
        break;
      }
      case 'note':
        await api('subjects/note', {id: form.dataset.id, note: data.note});
        state.subjects.find(item => item.id === Number(form.dataset.id)).note = data.note;
        tell('노트를 저장했습니다.');
        return;
      case 'upload':
        await api('subjects/' + form.dataset.id + '/upload', undefined, data.file);
        tell('자료를 올렸습니다.');
        break;
    }
    if (form.dataset.form === 'upload') {
      state = await api('state');
      const note = main.querySelector('textarea[name="note"]');
      const draft = note?.value;
      render();
      if (note && main.querySelector('textarea[name="note"]')) {
        main.querySelector('textarea[name="note"]').value = draft;
      }
    } else {
      await refresh();
    }
  } catch (error) {
    tell(error.message);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener('click', async event => {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const {action, id} = button.dataset;
  if (action === 'auth-mode') {
    signup = !signup;
    render();
    main.querySelector('input').focus();
    return;
  }
  if (action === 'day') {
    selected = id;
    render();
    main.querySelector('.day[aria-pressed=true]').focus();
    return;
  }
  button.disabled = true;
  try {
    if (action === 'logout') {
      await api('logout', {});
      signup = false;
      selected = days[0].key;
      location.hash = '#planner';
    } else if (action === 'color') {
      await api('color', {color: id});
    } else if (action === 'delete-task') {
      await api('tasks/delete', {id});
    } else if (action === 'delete-subject') {
      const subject = state.subjects.find(item => item.id === Number(id));
      if (!confirm(`'${subject.name}' 과목과 저장된 노트 및 자료를 모두 삭제할까요?`)) return;
      await api('subjects/delete', {id});
      tell('과목을 삭제했습니다.');
    } else if (action === 'delete-file') {
      if (!confirm('이 자료를 삭제할까요?')) return;
      await api('files/delete', {id});
      state.files = state.files.filter(file => file.id !== Number(id));
      button.closest('li').remove();
      const list = main.querySelector('.file-form + .rows');
      if (list && !list.children.length) {
        list.outerHTML = '<p class="muted empty">올린 자료가 없습니다.</p>';
      }
      return;
    }
    await refresh();
  } catch (error) {
    tell(error.message);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener('change', async event => {
  const checkbox = event.target;
  if (!checkbox.dataset.task) return;
  checkbox.disabled = true;
  try {
    await api('tasks/toggle', {id: checkbox.dataset.task});
    await refresh();
    main.querySelector('[data-task="' + checkbox.dataset.task + '"]')?.focus();
  } catch (error) {
    checkbox.checked = !checkbox.checked;
    tell(error.message);
  } finally {
    checkbox.disabled = false;
  }
});

window.addEventListener('hashchange', render);
refresh().catch(error => tell(error.message));
