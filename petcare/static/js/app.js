/**
 * app.js —— 店员侧前端公共库（IIFE 包一层，避免污染全局）
 *
 * 所有页面共用的能力都挂到 window.PetCare 上，页面里写 PetCare.api(...) 就能用。
 * 一共 8 个方法：请求封装、提示、表单错误渲染、表单提交、分页、弹窗。
 */
(function () {
  // 从页面 <meta name="csrf-token"> 里取 CSRF token —— Django 的写接口必须带它，否则 403
  const meta = document.querySelector('meta[name="csrf-token"]');
  const CSRF = meta ? meta.content : "";

  /** 右下角轻提示（不用 alert，避免打断操作）。type: ok / err / info */
  function toast(message, type) {
    const area = document.getElementById("toastArea");
    if (!area) { alert(message); return; }  // 兜底：页面没放提示容器就直接弹窗
    const el = document.createElement("div");
    el.className = "app-toast " + (type === "err" ? "err" : type === "info" ? "info" : "ok");
    el.textContent = message;
    area.appendChild(el);
    // 2.4 秒后淡出，动画结束再真正从 DOM 移除
    setTimeout(function () {
      el.style.transition = "opacity .25s";
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 260);
    }, 2400);
  }

  /**
   * 统一请求封装。整个项目唯一修改 fetch 细节的地方。
   * - 自动带 CSRF 与 X-Requested-With（后端据此判断是 Ajax）
   * - body 是 FormData 就直接传（用于图片上传），否则按 JSON 序列化
   * - 403 视为登录失效；网络异常也统一成 {status:false} 结构，调用方只需判 res.status
   * 返回值永远是后端那套 {"status":..., "data":..., "error":...}
   */
  async function api(url, options) {
    const opts = options || {};
    const init = {
      method: opts.method || "GET",
      credentials: "same-origin",  // 同源请求带上 session cookie
      headers: { "X-CSRFToken": CSRF, "X-Requested-With": "XMLHttpRequest" },
    };
    if (opts.body instanceof FormData) {
      init.body = opts.body;  // 注意：FormData 不能手动设 Content-Type，浏览器会自己带 boundary
    } else if (opts.body) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    try {
      const resp = await fetch(url, init);
      if (resp.status === 403) {
        // 403 一般是 CSRF 失效或会话过期，提示刷新后按"失败"处理，避免页面以为成功
        toast("登录状态已失效，请刷新页面重新登录", "err");
        return { status: false, error: { __all__: ["登录状态已失效"] } };
      }
      const data = await resp.json();
      return data;
    } catch (e) {
      toast("网络异常：" + e.message, "err");
      return { status: false, error: { __all__: ["网络异常"] } };
    }
  }

  /** 清掉上一次渲染的字段错误与顶部横幅，防止错误越积越多 */
  function clearErrors(form) {
    form.querySelectorAll(".is-invalid").forEach(function (el) { el.classList.remove("is-invalid"); });
    form.querySelectorAll(".field-error").forEach(function (el) { el.remove(); });
    const banner = form.querySelector(".form-banner");
    if (banner) { banner.remove(); }
  }

  /**
   * 把后端的字段级错误渲染到表单上。
   * 后端格式：{"phone": ["格式不正确"], "__all__": ["整体错误"]}
   * - __all__ / non_field_errors → 表单顶部红条
   * - 其他键 → 找到同名输入框，标红并在下面插入小字
   */
  function showErrors(form, errors) {
    clearErrors(form);
    if (!errors) { return; }
    const general = errors.__all__ || errors.non_field_errors;
    if (general && general.length) {
      const box = document.createElement("div");
      box.className = "alert alert-danger py-2 small form-banner";
      box.textContent = general.join("；");
      form.prepend(box);
    }
    Object.keys(errors).forEach(function (field) {
      if (field === "__all__" || field === "non_field_errors") { return; }
      const input = form.querySelector('[name="' + field + '"]');
      if (!input) { return; }  // 后端报的字段前端没有（比如 room），跳过不报错
      input.classList.add("is-invalid");
      const tip = document.createElement("div");
      tip.className = "field-error";
      tip.textContent = (errors[field] || []).join("；");
      // 输入框在 input-group 里时要往外挂一层，否则提示会被挤在窄格子里
      if (input.parentElement && input.parentElement.classList.contains("input-group")) {
        input.parentElement.parentElement.appendChild(tip);
      } else {
        input.parentElement.appendChild(tip);
      }
    });
  }

  /**
   * 提交表单的通用流程：清错误 → 禁用按钮防重复点 → POST → 失败自动渲染错误。
   * 返回后端结果，调用方拿到 res.status 为 true 时自己做成功后续（关弹窗、刷新列表等）。
   */
  async function submitForm(form, url) {
    clearErrors(form);
    const btn = form.querySelector('[type="submit"]');
    if (btn) { btn.disabled = true; }  // 防止双击产生两条重复数据
    const res = await api(url, { method: "POST", body: new FormData(form) });
    if (btn) { btn.disabled = false; }
    if (!res.status) { showErrors(form, res.error); }
    return res;
  }

  /**
   * 渲染分页条。meta 来自后端 paginate()：{total, number, total_pages, has_previous, has_next, page_range}。
   * page_range 里的 null 表示"省略号"，由后端 build_page_range 决定哪里省略。
   */
  function renderPager(meta, container, onGo) {
    if (!container) { return; }
    if (!meta) { container.innerHTML = ""; return; }
    container.innerHTML = "";

    const info = document.createElement("span");
    info.textContent = "共 " + meta.total + " 条 · 第 " + meta.number + "/" + (meta.total_pages || 1) + " 页";
    container.appendChild(info);

    const box = document.createElement("div");
    box.className = "pages";

    /** 造一个页码按钮；disabled 或 active 时都不绑点击事件 */
    function addBtn(label, page, disabled, active) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "pg" + (active ? " active" : "");
      b.textContent = label;
      b.disabled = !!disabled;
      if (!disabled && !active) { b.addEventListener("click", function () { onGo(page); }); }
      box.appendChild(b);
    }

    addBtn("上一页", meta.number - 1, !meta.has_previous, false);
    (meta.page_range || []).forEach(function (p) {
      if (p === null) {
        const span = document.createElement("span");
        span.className = "ellipsis";
        span.textContent = "…";
        box.appendChild(span);
      } else {
        addBtn(String(p), p, false, p === meta.number);
      }
    });
    addBtn("下一页", meta.number + 1, !meta.has_next, false);

    container.appendChild(box);
  }

  /** 打开 Bootstrap 弹窗（按 id），返回实例方便外面再操作 */
  function openModal(id) {
    const el = document.getElementById(id);
    if (!el) { return null; }
    const modal = bootstrap.Modal.getOrCreateInstance(el);
    modal.show();
    return modal;
  }

  /** 关闭 Bootstrap 弹窗（按 id） */
  function closeModal(id) {
    const el = document.getElementById(id);
    if (!el) { return; }
    bootstrap.Modal.getOrCreateInstance(el).hide();
  }

  // 统一暴露到全局命名空间 PetCare
  window.PetCare = {
    api: api, toast: toast, submitForm: submitForm, showErrors: showErrors,
    clearErrors: clearErrors, renderPager: renderPager, openModal: openModal, closeModal: closeModal,
  };
})();
