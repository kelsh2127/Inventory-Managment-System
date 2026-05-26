from django.db import migrations


class Migration(migrations.Migration):
    """
    Merge the two 0011 migrations that both depend on 0010:
      - 0011_merge_receiving_into_po_lease_into_sale  (adds sale_type, lease fields, etc.)
      - 0011_userprofile_language_theme               (adds language/ui_theme to UserProfile)
    """

    dependencies = [
        ('inventory', '0011_merge_receiving_into_po_lease_into_sale'),
        ('inventory', '0011_userprofile_language_theme'),
    ]

    operations = []
