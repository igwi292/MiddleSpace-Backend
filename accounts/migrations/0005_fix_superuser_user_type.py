from django.db import migrations


def fix_empty_user_type(apps, schema_editor):
    """
    create_superuser 로 생성된 계정 중 user_type이 빈 문자열('')인 경우
    'owner'로 교정한다.
    is_staff=True 조건을 함께 걸어 일반 방문자 계정에 영향을 주지 않는다.
    """
    User = apps.get_model('accounts', 'User')
    updated = User.objects.filter(is_staff=True, user_type='').update(user_type='owner')
    if updated:
        print(f'\n  [fix] {updated}개 superuser 계정 user_type → owner 수정')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_authevent'),
    ]

    operations = [
        migrations.RunPython(fix_empty_user_type, migrations.RunPython.noop),
    ]
