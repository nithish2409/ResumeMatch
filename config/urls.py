from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('portal.urls')),
]

# Serve only user profile images in development; keep private resumes & application PDFs protected
if settings.DEBUG:
    urlpatterns += [
        re_path(
            r'^media/profile_images/(?P<path>.*)$',
            serve,
            {'document_root': settings.MEDIA_ROOT / 'profile_images'},
        ),
    ]
