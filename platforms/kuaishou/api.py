"""Kuaishou GraphQL API client and SSR page fetcher with risk-control detection."""

from typing import Any, Dict, Optional

import requests

KUAISHOU_HOME_URL = 'https://www.kuaishou.com/'
KUAISHOU_GRAPHQL_URL = 'https://www.kuaishou.com/graphql'
KUAISHOU_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/128.0.0.0 Safari/537.36'
)

_VISION_VIDEO_DETAIL_QUERY = """
query visionVideoDetail($photoId: String, $type: String, $page: String, $webPageArea: String) {
  visionVideoDetail(photoId: $photoId, type: $type, page: $page, webPageArea: $webPageArea) {
    status
    type
    author {
      id
      name
      headerUrl
      __typename
    }
    photo {
      id
      duration
      caption
      likeCount
      timestamp
      coverUrl
      photoUrl
      photoH265Url
      videoRatio
      manifest
      ext_params
      __typename
    }
    tags {
      type
      name
      __typename
    }
    collection {
      id
      name
      __typename
    }
    __typename
  }
}
""".strip()

_VISION_PROFILE_PHOTO_LIST_QUERY = """
query visionProfilePhotoList($pcursor: String, $userId: String, $page: String, $webPageArea: String) {
  visionProfilePhotoList(pcursor: $pcursor, userId: $userId, page: $page, webPageArea: $webPageArea) {
    result
    llsid
    webPageArea
    pcursor
    feeds {
      type
      author {
        id
        name
        __typename
      }
      photo {
        id
        duration
        caption
        timestamp
        coverUrl
        photoUrl
        photoH265Url
        manifest
        ext_params
        isTop
        __typename
      }
      __typename
    }
    __typename
  }
}
""".strip()


_VISION_COLLECTION_PHOTO_LIST_QUERY = """
query visionCollectionPhotoList($collectionId: String, $pcursor: String, $page: String) {
  visionCollectionPhotoList(collectionId: $collectionId, pcursor: $pcursor, page: $page) {
    result
    pcursor
    collection {
      id
      name
      totalCount
      __typename
    }
    feeds {
      type
      author {
        id
        name
        __typename
      }
      photo {
        id
        duration
        caption
        timestamp
        coverUrl
        photoUrl
        photoH265Url
        manifest
        ext_params
        __typename
      }
      __typename
    }
    __typename
  }
}
""".strip()


class KuaishouApiError(RuntimeError):
    """Structured error raised when Kuaishou GraphQL or SSR requests fail."""


def build_cookie_header(cookies: Optional[dict]) -> str:
    if not cookies:
        return ''
    return '; '.join(f'{k}={v}' for k, v in cookies.items() if k and v is not None)


def build_headers(cookies: Optional[dict], *, referer: str = KUAISHOU_HOME_URL) -> Dict[str, str]:
    headers = {
        'User-Agent': KUAISHOU_USER_AGENT,
        'Referer': referer,
        'Origin': 'https://www.kuaishou.com',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }
    cookie_str = build_cookie_header(cookies)
    if cookie_str:
        headers['Cookie'] = cookie_str
    return headers


def _check_response_errors(payload: Any, operation: str) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise KuaishouApiError('快手接口返回了空白或非 JSON 响应，登录状态可能已失效，请重新扫码登录')

    errors = payload.get('errors')
    if isinstance(errors, list) and errors:
        first_msg = str((errors[0] or {}).get('message') or errors[0])
        lower = first_msg.lower()
        if any(k in lower for k in ('captcha', 'verify', 'slider', 'risk', 'forbidden')):
            raise KuaishouApiError(f'快手接口触发风控验证（{first_msg}），请重新扫码登录或稍后重试')
        if any(k in lower for k in ('login', 'auth', 'cookie', 'token', 'unauth')):
            raise KuaishouApiError(f'快手登录状态已失效（{first_msg}），请重新扫码登录')
        raise KuaishouApiError(f'快手接口异常（{operation}）: {first_msg}')

    data = payload.get('data')
    if not isinstance(data, dict):
        raise KuaishouApiError('快手接口返回空数据，登录状态可能已失效，请重新扫码登录')
    return data


def graphql_request(
    operation_name: str,
    query: str,
    variables: Dict[str, Any],
    cookies: Optional[dict],
    *,
    referer: str = KUAISHOU_HOME_URL,
    timeout: int = 15,
) -> Dict[str, Any]:
    headers = build_headers(cookies, referer=referer)
    headers['Content-Type'] = 'application/json'
    body = {
        'operationName': operation_name,
        'variables': variables,
        'query': query,
    }
    resp = requests.post(KUAISHOU_GRAPHQL_URL, json=body, headers=headers, timeout=timeout)
    if resp.status_code in (401, 403):
        raise KuaishouApiError(f'快手接口拒绝访问（HTTP {resp.status_code}），登录状态可能已失效，请重新扫码登录')
    if resp.status_code >= 400:
        raise KuaishouApiError(f'快手接口请求失败（HTTP {resp.status_code}）')

    text = (resp.text or '').strip()
    if not text:
        raise KuaishouApiError('快手接口返回了空白响应，登录状态可能已失效或触发风控验证')
    lower_head = text[:500].lower()
    if 'captcha' in lower_head and not text.startswith('{'):
        raise KuaishouApiError('快手接口触发安全验证，请在浏览器重新扫码登录后重试')

    try:
        payload = resp.json()
    except ValueError as exc:
        raise KuaishouApiError('快手接口返回了非 JSON 内容，登录状态可能已失效或触发验证') from exc
    return _check_response_errors(payload, operation_name)


def fetch_video_detail(photo_id: str, cookies: Optional[dict]) -> Dict[str, Any]:
    data = graphql_request(
        'visionVideoDetail',
        _VISION_VIDEO_DETAIL_QUERY,
        {'photoId': photo_id, 'page': 'detail'},
        cookies,
        referer=f'https://www.kuaishou.com/short-video/{photo_id}',
    )
    return data.get('visionVideoDetail') or {}


def fetch_profile_photos(
    user_id: str,
    cookies: Optional[dict],
    pcursor: str = '',
) -> Dict[str, Any]:
    data = graphql_request(
        'visionProfilePhotoList',
        _VISION_PROFILE_PHOTO_LIST_QUERY,
        {'userId': user_id, 'pcursor': pcursor or '', 'page': 'profile'},
        cookies,
        referer=f'https://www.kuaishou.com/profile/{user_id}',
    )
    return data.get('visionProfilePhotoList') or {}


def fetch_collection_photos(
    collection_id: str,
    cookies: Optional[dict],
    pcursor: str = '',
) -> Dict[str, Any]:
    data = graphql_request(
        'visionCollectionPhotoList',
        _VISION_COLLECTION_PHOTO_LIST_QUERY,
        {'collectionId': collection_id, 'pcursor': pcursor or '', 'page': 'collection'},
        cookies,
        referer=f'https://www.kuaishou.com/collection/{collection_id}',
    )
    return data.get('visionCollectionPhotoList') or {}


def fetch_page_html(url: str, cookies: Optional[dict], *, timeout: int = 15) -> str:
    headers = build_headers(cookies, referer=KUAISHOU_HOME_URL)
    headers['Accept'] = 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
    resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    if resp.status_code in (401, 403):
        raise KuaishouApiError(f'快手页面拒绝访问（HTTP {resp.status_code}），请重新扫码登录')
    if resp.status_code >= 400:
        raise KuaishouApiError(f'快手页面请求失败（HTTP {resp.status_code}）')
    return resp.text or ''
