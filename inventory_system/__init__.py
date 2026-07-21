import pymysql
from django.db.backends.mysql import features as mysql_features

pymysql.install_as_MySQLdb()


def _patch_mariadb_version_check():
    if getattr(mysql_features.DatabaseFeatures, "_ims_patched", False):
        return

    def minimum_database_version(self):
        if self.connection.mysql_is_mariadb:
            return (10, 4)
        return (8,)

    mysql_features.DatabaseFeatures.minimum_database_version = property(minimum_database_version)
    mysql_features.DatabaseFeatures._ims_patched = True


_patch_mariadb_version_check()
