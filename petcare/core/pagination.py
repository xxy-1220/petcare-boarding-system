"""自定义分页：页码过多时用省略号，配合前端 PetCare.renderPager 使用。"""

from django.core.paginator import EmptyPage, Paginator

PAGE_SIZE = 8  # 全站列表统一的每页条数


def build_page_range(number: int, num_pages: int, on_each_side: int = 1, on_ends: int = 1) -> list:
    """生成页码序列：首页、尾页，加上当前页左右各 on_each_side 页，断档处插 None。

    None 是给前端画省略号"…"的占位符，不是真实页码。
    例：当前第 6 页 / 共 20 页，返回 [1, None, 5, 6, 7, None, 20]。
    """
    if num_pages <= 0:
        return []

    # 首页与尾页（各自 on_ends 个）
    pages = set(range(1, min(num_pages, on_ends) + 1))
    pages |= set(range(max(1, num_pages - on_ends + 1), num_pages + 1))
    # 当前页左右各 on_each_side 页，越界位置由 max/min 夹住
    pages |= set(range(max(1, number - on_each_side), min(num_pages, number + on_each_side) + 1))

    result, last = [], 0
    for page in sorted(pages):
        if last and page - last > 1:
            # 和上一页之间断了号，插一个省略号占位
            result.append(None)
        result.append(page)
        last = page
    return result


def paginate(queryset, page_number, page_size: int = PAGE_SIZE):
    """分页，返回 (当前页对象列表, 给前端的元信息 dict)。

    page_number 越界（例如 ?page=999）时兜底到最后一页，避免直接抛 EmptyPage。
    """
    paginator = Paginator(queryset, page_size)
    try:
        page = paginator.page(page_number)
    except EmptyPage:
        page = paginator.page(paginator.num_pages or 1)

    meta = {
        "number": page.number,                                  # 当前页码
        "total_pages": paginator.num_pages,                     # 总页数
        "total": paginator.count,                               # 总条数
        "has_previous": page.has_previous(),                    # 是否有上一页（控制按钮禁用）
        "has_next": page.has_next(),                            # 是否有下一页
        "page_range": build_page_range(page.number, paginator.num_pages),  # 带省略号占位的页码
        "page_size": page_size,
    }
    return page.object_list, meta
