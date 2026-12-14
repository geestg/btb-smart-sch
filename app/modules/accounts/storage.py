from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    def url(self, name):
        raise ValueError("Berkas privat tidak memiliki URL publik. Gunakan unduhan yang memeriksa izin server.")
