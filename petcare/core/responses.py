"""全站统一 JSON 响应结构。

前端只认 `status` 字段判断成功/失败，不看 HTTP 状态码，
所以失败也返回 200，避免 fetch 落入不同分支、错误处理散落各处。
"""

from django.http import JsonResponse


def ok(data=None):
    """成功响应：status=True，业务数据放 data，error 为空。"""
    return JsonResponse({"status": True, "data": data, "error": None})


def fail(error):
    """失败响应，HTTP 状态码仍是 200。

    error 可以直接传字符串（自动包成 {"__all__": [消息]}，渲染到表单顶部横幅），
    也可以传 {"字段名": ["错误1", ...]} 的字典，前端按字段名挂到对应输入框下面。
    """
    if isinstance(error, str):
        error = {"__all__": [error]}
    return JsonResponse({"status": False, "data": None, "error": error}, status=200)


def form_errors(form):
    """把 Django 表单的 errors 转成可 JSON 序列化的 {字段: [消息, ...]}。"""
    return {field: [str(message) for message in errors] for field, errors in form.errors.items()}
