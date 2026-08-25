"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import re

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve as static_serve

from stores.views import StoreQRCodeRedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('q/<uuid:token>/', StoreQRCodeRedirectView.as_view(), name='store-qr-redirect'),
    path('api/v1/public/', include('backend.api_public_urls')),
    path('api/v1/owner/', include('backend.api_owner_urls')),
    path('api/v1/admin/', include('backend.api_admin_urls')),
    path('api/accounts/', include('accounts.urls')),
    path('api/stores/', include('stores.urls')),
    path('api/records/', include('records.urls')),
]

# 업로드된 미디어 파일 서빙.
# Azure App Service + gunicorn 구성에서 nginx/CDN 이 앞단에 없으므로
# Django 가 직접 서빙한다. WhiteNoise 는 startup 시점에 파일 목록을 스캔하기 때문에
# 런타임에 업로드되는 미디어에는 적합하지 않아 django.views.static.serve 를 사용한다.
# DEBUG=True/False 무관하게 동작한다 (개발/프로덕션 동일 경로).
_media_prefix = re.escape(settings.MEDIA_URL.lstrip('/'))
urlpatterns += [
    re_path(
        rf'^{_media_prefix}(?P<path>.*)$',
        static_serve,
        {'document_root': settings.MEDIA_ROOT},
    ),
]
