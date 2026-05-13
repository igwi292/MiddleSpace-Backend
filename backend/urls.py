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
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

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

# DEBUG 모드에서는 업로드된 미디어 파일을 Django가 직접 서빙 (프로덕션은 nginx/CDN)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
